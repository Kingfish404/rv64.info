/* Single-thread dependent loads in private memory, one pointer per cache line. */
#define _GNU_SOURCE
#include <linux/perf_event.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

enum { LINE = 64, LIMIT = 32 * 1024 * 1024, STEPS = 8192, SAMPLES = 15 };
struct node {
	struct node *next;
	unsigned char pad[LINE - sizeof(void *)];
};
static_assert(sizeof(struct node) == LINE);
struct counts {
	uint64_t cycles, enabled, running;
};
struct sample {
	uint64_t cycles, ns;
	bool valid;
};
static int pmu = -1;
static uint64_t fixed_hz;
static uint64_t overhead_c, overhead_t;
static struct node *pool;
static unsigned order[LIMIT / LINE];
static unsigned rng;

static void fail(const char *reason) {
	perror(reason);
	exit(EXIT_FAILURE);
}

static unsigned random_word(void) {
	rng ^= rng << 13;
	rng ^= rng >> 17;
	rng ^= rng << 5;
	return rng;
}

static uint64_t now(void) {
	struct timespec ts;
	if (clock_gettime(CLOCK_MONOTONIC_RAW, &ts))
		fail("clock");
	return (uint64_t)ts.tv_sec * 1000000000UL + (uint64_t)ts.tv_nsec;
}

static long switches(void) {
	struct rusage r;
	if (getrusage(RUSAGE_THREAD, &r))
		fail("getrusage");
	return r.ru_nvcsw + r.ru_nivcsw;
}

static uint64_t read_fixed_clock(int cpu) {
	char path[128];
	snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpufreq", cpu);
	if (access(path, F_OK) == 0)
		return 0;
	FILE *f = fopen("/proc/device-tree/cpus/cpu@0/clock-frequency", "rb");
	if (!f)
		return 0;
	unsigned char b[4];
	bool ok = fread(b, 1, sizeof b, f) == sizeof b;
	fclose(f);
	if (!ok)
		return 0;
	uint64_t hz = ((uint64_t)b[0] << 24) | ((uint64_t)b[1] << 16) | ((uint64_t)b[2] << 8) | (uint64_t)b[3];
	return hz >= 100000000UL ? hz : 0;
}

static struct counts ticks(void) {
	struct counts c = {0};
	if (fixed_hz) {
		uint64_t t = now();
		c.cycles = (t / 1000000000UL) * fixed_hz + ((t % 1000000000UL) * fixed_hz) / 1000000000UL;
		c.enabled = t;
		c.running = t;
		return c;
	}
	if (read(pmu, &c, sizeof c) != sizeof c)
		fail("read cycles");
	return c;
}

/* Each address depends on the preceding ld. Inline assembly fixes the loop shape. */
static struct node *walk(struct node *p, unsigned groups) {
	if (groups) {
		__asm__ volatile(
			".option push\n.option norvc\n.balign 64\n1:\n"
			".rept 64\nld %0,0(%0)\n.endr\n"
			"addi %1,%1,-1\nbnez %1,1b\n.option pop"
			: "+r"(p), "+r"(groups) : : "memory");
	}
	return p;
}

static struct sample measure(struct node **cursor, unsigned groups) {
	long before = switches();
	uint64_t start = now();
	struct counts a = ticks();
	*cursor = walk(*cursor, groups);
	struct counts b = ticks();
	uint64_t elapsed = now() - start;
	bool clean = before == switches() && (fixed_hz || (b.enabled > a.enabled && b.running - a.running == b.enabled - a.enabled));
	return (struct sample){b.cycles - a.cycles, elapsed, clean};
}

static void calibrate(void) {
	struct perf_event_attr attr = {
		.type = PERF_TYPE_HARDWARE, .size = sizeof attr, .config = PERF_COUNT_HW_CPU_CYCLES,
		.pinned = 1, .exclude_kernel = 1, .exclude_hv = 1,
		.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING,
	};
	pmu = (int)syscall(SYS_perf_event_open, &attr, 0, -1, -1, 0);
	if (pmu < 0) {
		fixed_hz = read_fixed_clock(sched_getcpu());
		if (!fixed_hz)
			fail("performance counter");
	}
	pool->next = pool;
	struct node *cursor = pool;
	uint64_t start = now();
	do {
		cursor = walk(cursor, 128);
	} while (now() - start < 100000000);
	overhead_c = UINT64_MAX;
	overhead_t = UINT64_MAX;
	for (unsigned i = 0; i < 101; i++) {
		struct sample s = measure(&cursor, 0);
		if (s.valid && s.cycles < overhead_c)
			overhead_c = s.cycles;
		if (s.valid && s.ns < overhead_t)
			overhead_t = s.ns;
	}
	if (overhead_c == UINT64_MAX || overhead_t == UINT64_MAX)
		fail("calibration");
	printf("M\tbase_cycles\t%lu\nM\tbase_ns\t%lu\nM\tcounter\t%s\n",
		overhead_c, overhead_t, fixed_hz ? "clock-fixed" : "perf-user");
}

static void sweep(unsigned pass, const char *pattern, unsigned n, unsigned stride, bool shuffle) {
	if ((n - 1) * stride >= LIMIT / LINE)
		exit(EXIT_FAILURE);
	for (unsigned i = 0; i < n; ++i) {
		unsigned j = shuffle ? random_word() % (i + 1) : i;
		order[i] = order[j];
		order[j] = i * stride;
	}
	for (unsigned i = 0; i < n; ++i)
		pool[order[i]].next = &pool[order[(i + 1) % n]];
	struct node *cursor = &pool[order[0]];
	cursor = walk(cursor, (2 * n + STEPS + 63) / 64);
	unsigned goal = (n + STEPS - 1) / STEPS;
	if (goal < SAMPLES)
		goal = SAMPLES;
	unsigned accepted = 0;
	for (unsigned i = 0; accepted < goal && i < 12 * goal; i++) {
		struct sample s = measure(&cursor, STEPS / 64);
		if (cursor < pool || cursor >= pool + LIMIT / LINE)
			exit(EXIT_FAILURE);
		bool valid = s.valid && s.cycles > overhead_c && s.ns > overhead_t;
		printf("P\t%u\t%s\t%u\t%u\t%u\t%lu\t%lu\t%d\n", pass, pattern,
			n, stride * LINE, STEPS, s.cycles, s.ns, valid);
		if (valid)
			accepted++;
	}
	if (accepted < goal)
		exit(EXIT_FAILURE);
}

int main(void) {
	int cpu = sched_getcpu();
	unsigned sets = 0;
	for (unsigned i = 0; i < 8; i++) {
		char name[180], type[32];
		snprintf(name, sizeof name, "/sys/devices/system/cpu/cpu%d/cache/index%u/type", cpu, i);
		FILE *in = fopen(name, "r");
		if (!in)
			break;
		bool data = fscanf(in, "%31s", type) == 1 && type[0] == 'D';
		fclose(in);
		if (data) {
			snprintf(name, sizeof name, "/sys/devices/system/cpu/cpu%d/cache/index%u/number_of_sets", cpu, i);
			in = fopen(name, "r");
			if (!in || fscanf(in, "%u", &sets) != 1)
				fail("L1 data sets");
			fclose(in);
			break;
		}
	}
	if (!sets)
		exit(EXIT_FAILURE);
	pool = mmap(nullptr, LIMIT, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	if (pool == MAP_FAILED)
		fail("mmap");
	int advised = madvise(pool, LIMIT, MADV_NOHUGEPAGE);
	printf("M\tcpu\t%d\nM\tpage_size\t%ld\nM\tnohugepage\t%d\n", cpu, sysconf(_SC_PAGESIZE), !advised);
	calibrate();
	for (unsigned pass = 0; pass < 2; pass++) {
		rng = pass ? 0x95271129U : 0x718c71d1U;
		/* Quarter-octave points, repeated in reverse order with another permutation. */
		for (unsigned i = 0; i <= 60; i++) {
			unsigned j = pass ? 60 - i : i;
			unsigned nodes = (16U << (j / 4)) * (4 + j % 4) / 4;
			sweep(pass, "random", nodes, 1, true);
			sweep(pass, "sequential", nodes, 1, false);
		}
		for (unsigned n = 1; n <= 16; n++) {
			sweep(pass, "way", n, sets, false);
			sweep(pass, "offset", n, sets + 1, false);
		}
		fflush(stdout);
	}
	if (pmu >= 0)
		close(pmu);
	munmap(pool, LIMIT);
	puts("END");
	return 0;
}

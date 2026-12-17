#define _GNU_SOURCE
#include <linux/perf_event.h>
#include <sched.h>
#include <setjmp.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/auxv.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

typedef unsigned long function(unsigned long, void *);
struct job {
	function *run;
	unsigned id;
	const char *mode;
	const char *ext;
	bool vector;
};
#include "kernels.h"
#include "eligibility.h"

enum { JOBS = sizeof jobs / sizeof *jobs, PASSES = 2, SAMPLES = 11, TARGET = 320000 };
struct counter {
	uint64_t cycles, enabled, running;
};
struct delta {
	uint64_t cycles, ns, vl;
	bool clean;
};

static sigjmp_buf recovery;
static int pmu = -1;
static uint64_t fixed_hz;
static _Alignas(4096) unsigned char memory[8192];
static char isa[2048];
static unsigned long vlenb;
static unsigned long arch_id, impl_id;
static const struct eligibility *selected_checks;
static uint64_t base_cycles, base_ns;
static unsigned order[JOBS];
static bool skip[JOBS];

static void fault(int sig) {
	siglongjmp(recovery, sig);
}

static void die(const char *message) {
	perror(message);
	exit(EXIT_FAILURE);
}

static uint64_t now(void) {
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC_RAW, &t) < 0)
		die("clock");
	return (uint64_t)t.tv_sec * 1000000000UL + (uint64_t)t.tv_nsec;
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

static struct counter read_counter(void) {
	struct counter c = {0};
	if (fixed_hz) {
		uint64_t t = now();
		c.cycles = (t / 1000000000UL) * fixed_hz + ((t % 1000000000UL) * fixed_hz) / 1000000000UL;
	} else if (pmu < 0) {
		__asm__ volatile("rdcycle %0" : "=r"(c.cycles) : : "memory");
	} else if (read(pmu, &c, sizeof c) != sizeof c) {
		fputs("Hardware counter unavailable on selected CPU\n", stderr);
		exit(EXIT_FAILURE);
	}
	return c;
}

static long switches(void) {
	struct rusage r;
	if (getrusage(RUSAGE_THREAD, &r))
		die("getrusage");
	return r.ru_nivcsw + r.ru_nvcsw;
}

static struct delta measure(function *run, uint64_t n) {
	long before = switches();
	uint64_t t0 = now();
	struct counter c0 = read_counter();
	unsigned long vl = run(n, memory);
	struct counter c1 = read_counter();
	uint64_t elapsed = now() - t0;
	bool ok = before == switches() && c1.enabled - c0.enabled == c1.running - c0.running;
	return (struct delta){c1.cycles - c0.cycles, elapsed, vl, ok};
}

static void read_cpu(void) {
	FILE *in = fopen("/proc/cpuinfo", "r");
	char line[4096];
	int selected = sched_getcpu();
	if (!in || selected < 0)
		die("cpuinfo");
	printf("M\tcpu\t%d\n", selected);
	int cpu = -1;
	while (fgets(line, sizeof line, in)) {
		char *value = strchr(line, ':');
		if (!value)
			continue;
		*value++ = '\0';
		line[strcspn(line, "\t")] = '\0';
		value += strspn(value, " \t");
		value[strcspn(value, "\n")] = '\0';
		if (!strcmp(line, "processor"))
			cpu = atoi(value);
		if (cpu != selected)
			continue;
		if (!strcmp(line, "marchid"))
			arch_id = strtoul(value, nullptr, 0);
		if (!strcmp(line, "mimpid"))
			impl_id = strtoul(value, nullptr, 0);
		if (!strcmp(line, "isa")) {
			if (strlen(value) >= sizeof isa)
				abort();
			strcpy(isa, value);
		}
		if (!strcmp(line, "isa") || !strcmp(line, "marchid") || !strcmp(line, "mimpid") ||
			!strcmp(line, "mvendorid") || !strcmp(line, "model name") || !strcmp(line, "uarch"))
			printf("M\t%s\t%s\n", line, value);
	}
	fclose(in);
	if ((getauxval(AT_HWCAP) & (1UL << ('V' - 'A'))) && !sigsetjmp(recovery, 1))
		__asm__ volatile("csrr %0,0xc22" : "=r"(vlenb));
	printf("M\tvlenb\t%lu\n", vlenb);
}

static bool has_ext(const struct job *j) {
	if (j->vector && !vlenb)
		return false;
	if (j->ext[0] != 'z')
		return true;
	size_t len = strlen(j->ext);
	const char *pos = isa;
	while ((pos = strchr(pos, '_'))) {
		pos++;
		if (!strncmp(pos, j->ext, len) && (pos[len] == '_' || !pos[len]))
			return true;
	}
	return false;
}

static unsigned long empty(unsigned long n, void *addr) {
	(void)n;
	(void)addr;
	return 0;
}

static bool works(void) {
	if (sigsetjmp(recovery, 1))
		return false;
	uint64_t start = read_counter().cycles;
	for (unsigned i = 0; i < 100000; i++)
		__asm__ volatile("nop");
	uint64_t diff = read_counter().cycles - start;
	return diff > 20000 && diff < 50000000;
}

static void counters(void) {
	struct perf_event_attr attr = {
		.type = PERF_TYPE_HARDWARE, .size = sizeof attr, .config = PERF_COUNT_HW_CPU_CYCLES,
		.exclude_kernel = 1, .exclude_hv = 1, .pinned = 1,
		.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING,
	};
	pmu = (int)syscall(SYS_perf_event_open, &attr, 0, -1, -1, 0);
	if (pmu >= 0 && !works()) {
		close(pmu);
		pmu = -1;
	}
	if (pmu < 0 && !works()) {
		fixed_hz = read_fixed_clock(sched_getcpu());
		if (!fixed_hz || !works()) {
			fputs("No functioning hardware cycle counter\n", stderr);
			exit(EXIT_FAILURE);
		}
	}
	printf("M\tcounter\t%s\n", pmu >= 0 ? "perf-user" : fixed_hz ? "clock-fixed" : "rdcycle");
	// Bring a schedutil-governed core up to its working frequency before calibration.
	uint64_t start = now();
	do {
		for (unsigned i = 0; i < 10000; i++)
			__asm__ volatile("nop");
	} while (now() - start < 150000000);
	uint64_t min_ns = UINT64_MAX, min_c = UINT64_MAX;
	for (unsigned i = 0; i < 101; i++) {
		struct delta d = measure(empty, 1);
		if (d.clean && (d.cycles > 0 || fixed_hz)) {
			if (min_ns > d.ns)
				min_ns = d.ns;
			if (min_c > d.cycles)
				min_c = d.cycles;
		}
	}
	base_cycles = min_c;
	base_ns = min_ns;
	if (min_c == UINT64_MAX)
		exit(EXIT_FAILURE);
	printf("M\tbase_cycles\t%lu\nM\tbase_ns\t%lu\n", min_c, min_ns);
	printf("M\tpasses\t%d\nM\tsamples\t%d\nM\ttarget\t%d\n", PASSES, SAMPLES, TARGET);
}

static bool warm(const struct job *j, bool check) {
	if (!check) {
		unsigned char verdict = selected_checks->verdict[j->id];
		if (verdict >= 2) {
			printf("S\t%u\t%s\t%s\n", j->id, j->mode, verdict == 2 ? "SIGILL" : "value-mismatch");
			return false;
		}
		if (!has_ext(j) && (!verdict || (j->vector && !vlenb))) {
			printf("S\t%u\t%s\tno-%s\n", j->id, j->mode, j->vector && !vlenb ? "v" : j->ext);
			return false;
		}
	}
	if (sigsetjmp(recovery, 1)) {
		printf("S\t%u\t%s\tSIGILL\n", j->id, j->mode);
		return false;
	}
	memset(memory, 0x35, sizeof memory);
	void *address = memory;
	memcpy(memory, &address, sizeof address);
	uint64_t vl = j->run(3, memory);
	if (check)
		printf("Q\t%u\t%s\t%lu\n", j->id, j->mode, vl);
	return true;
}

static void profile(const struct job *j, unsigned pass) {
	// The pilot also warms each loop after unrelated jobs and the signal probe.
	uint64_t n = 32;
	for (unsigned step = 0; step < 3; step++) {
		struct delta trial = measure(j->run, n);
		if (!trial.clean)
			continue;
		uint64_t cost = trial.cycles > base_cycles ? trial.cycles - base_cycles : 1;
		if (cost > TARGET / 2 && cost < TARGET * 2)
			break;
		n = n * TARGET / cost;
		if (n < 4)
			n = 4;
		if (n > 500000)
			n = 500000;
	}
	unsigned valid = 0;
	for (unsigned i = 0; i < 4*SAMPLES && valid < SAMPLES; i++) {
		struct delta d = measure(j->run, n);
		bool good = d.clean && d.cycles > base_cycles && d.ns > base_ns && d.cycles < 1000000000;
		printf("R\t%u\t%s\t%u\t%lu\t%lu\t%lu\t%lu\t%d\n", j->id, j->mode,
			pass, d.vl, n, d.cycles, d.ns, good);
		if (good)
			valid++;
	}
}

int main(int argc, char **argv) {
	bool check = argc == 2 && !strcmp(argv[1], "check");
	struct sigaction action = {.sa_handler = fault};
	sigemptyset(&action.sa_mask);
	if (sigaction(SIGILL, &action, nullptr))
		die("sigaction");
	read_cpu();
	if (!check) {
		if (!isa[0] || vlenb > 32)
			return EXIT_FAILURE;
		for (size_t i = 0; i < sizeof permits / sizeof *permits; i++)
			if (argc == 2 && !strcmp(argv[1], permits[i].tag) && arch_id == permits[i].arch &&
				impl_id == permits[i].impl)
				selected_checks = &permits[i];
		if (!selected_checks)
			die("Missing output checks for this processor");
		counters();
	}
	for (unsigned i = 0; i < JOBS; i++)
		order[i] = i;
	uint32_t state = 12345;
	for (unsigned pass = 0; pass < (check ? 1 : PASSES); pass++) {
		for (unsigned i = JOBS - 1; i > 0; i--) {
			state = 1664525U * state + 1013904223U;
			unsigned k = state % (i + 1), tmp = order[i];
			order[i] = order[k];
			order[k] = tmp;
		}
		for (unsigned i = 0; i < JOBS; i++) {
			unsigned idx = order[i];
			const struct job *job = &jobs[idx];
			if (skip[idx])
				continue;
			if (!warm(job, check)) {
				skip[idx] = true;
				continue;
			}
			if (!check)
				profile(job, pass);
		}
		fflush(stdout);
	}
	puts("END");
	return 0;
}

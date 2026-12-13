#define _GNU_SOURCE
#include <sched.h>
#include <setjmp.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/auxv.h>

typedef void operation(const unsigned long *args, unsigned char *out);
struct check {
	operation *run;
	unsigned id;
	const char *mode;
	unsigned kind;
	unsigned long vl[2], bytes[2];
};
#include "values.h"

static sigjmp_buf recovery;
static _Alignas(512) unsigned char result[3][512];

static void fault(int sig) {
	siglongjmp(recovery, sig);
}

static void test_value(const struct check *item, unsigned idx) {
	printf("V\t%u\t%s\t%lu\t", item->id, item->mode, item->vl[idx]);
	if (sigsetjmp(recovery, 1)) {
		puts("SIGILL");
		return;
	}
	memset(result, 0, sizeof result);
	for (unsigned i = 0; i < 3; i++) {
		const unsigned long *xy = inputs[item->kind][i];
		const unsigned long args[] = {xy[0], xy[1], item->vl[idx]};
		item->run(args, result[i]);
	}
	for (unsigned i = 0; i < 3; i++)
		for (unsigned j = 0; j < item->bytes[idx]; j++)
			printf("%02x", (unsigned)result[i][j]);
	putchar('\n');
}

int main(int argc, char **argv) {
	struct sigaction action = {.sa_handler = fault};
	sigemptyset(&action.sa_mask);
	if (sigaction(SIGILL, &action, nullptr))
		return 1;
	unsigned long length = 0;
	if (getauxval(AT_HWCAP) & (1UL << ('V' - 'A')))
		__asm__ volatile("csrr %0,0xc22" : "=r"(length));
	printf("M\tcpu\t%d\nM\tvlenb\t%lu\n", sched_getcpu(), length);
	for (size_t i = 0; i < sizeof checks / sizeof *checks; i++) {
		const struct check *item = &checks[i];
		if (!length && item->vl[0])
			continue;
		test_value(item, length == 32 ? 1U : 0U);
		if (argc == 2 && !strcmp(argv[1], "x100") && item->vl[0] != item->vl[1])
			test_value(item, 0);
	}
	puts("END");
	return 0;
}

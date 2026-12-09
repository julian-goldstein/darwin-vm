#include <unistd.h>
#include <fcntl.h>
#include <sys/wait.h>
#include <sys/mount.h>
#include <stdlib.h>

static void run(char *const argv[]) {
    pid_t p = fork();
    if (p == 0) { execv(argv[0], argv); _exit(127); }
    if (p > 0) { int st; waitpid(p, &st, 0); }
}

int main(void) {
    for (int i = 0; i < 300 && access("/dev/disk1s1", F_OK); i++) usleep(200000);
    for (int i = 0; i < 300 && access("/dev/disk1s3", F_OK); i++) usleep(200000);
    char *s[]   = {"/sbin/mount_apfs","-o","rdonly","/dev/disk1s1","/mnt1",0};
    run(s);
    char *dta[] = {"/sbin/mount_apfs","/dev/disk1s3","/mnt1/private/var",0};
    run(dta);
    // devfs via syscall (no mount_devfs helper on the ramdisk)
    mount("devfs", "/mnt1/dev", 0, 0);
    chroot("/mnt1");
    chdir("/");
    char *ld[] = {"/sbin/launchd",0};
    execv("/sbin/launchd", ld);
    return 42;
}

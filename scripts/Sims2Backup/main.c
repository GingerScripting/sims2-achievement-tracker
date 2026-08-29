/* Sims2Backup — a minimal app bundle wrapper around sims2_backup.sh.
 *
 * Exists only to give the backup job its own TCC identity. Granting Full Disk
 * Access to /bin/zsh would cover every shell script on the machine; granting it
 * to this bundle covers exactly this job.
 *
 * The script is run as a CHILD process rather than via exec(), so this signed
 * bundle remains the responsible process for TCC and the grant applies to the
 * work the script does.
 */
#include <mach-o/dyld.h>
#include <libgen.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

int main(void) {
    char exec_path[PATH_MAX];
    uint32_t size = sizeof(exec_path);
    if (_NSGetExecutablePath(exec_path, &size) != 0) {
        fprintf(stderr, "Sims2Backup: cannot resolve own path\n");
        return 1;
    }

    /* .../Contents/MacOS/Sims2Backup -> .../Contents/Resources/sims2_backup.sh */
    char resolved[PATH_MAX];
    if (realpath(exec_path, resolved) == NULL) {
        fprintf(stderr, "Sims2Backup: realpath failed\n");
        return 1;
    }
    char *macos_dir = dirname(resolved);          /* .../Contents/MacOS   */
    char *contents  = dirname(strdup(macos_dir)); /* .../Contents         */

    char script[PATH_MAX];
    if (snprintf(script, sizeof(script), "%s/Resources/sims2_backup.sh",
                 contents) >= (int)sizeof(script)) {
        fprintf(stderr, "Sims2Backup: script path too long\n");
        return 1;
    }

    pid_t pid = fork();
    if (pid < 0) {
        perror("Sims2Backup: fork");
        return 1;
    }
    if (pid == 0) {
        execl("/bin/zsh", "zsh", script, (char *)NULL);
        perror("Sims2Backup: exec /bin/zsh");
        _exit(127);
    }

    int status = 0;
    if (waitpid(pid, &status, 0) < 0) {
        perror("Sims2Backup: waitpid");
        return 1;
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}

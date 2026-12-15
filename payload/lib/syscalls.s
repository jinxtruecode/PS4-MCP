.code64
.text
.section .text.nosys,"ax"
.globl nosys
nosys:
movq $0, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sys_exit,"ax"
.globl sys_exit
sys_exit:
movq $1, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fork,"ax"
.globl fork
fork:
movq $2, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.read,"ax"
.globl read
read:
movq $3, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.write,"ax"
.globl write
write:
movq $4, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.open,"ax"
.globl open
open:
movq $5, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.close,"ax"
.globl close
close:
movq $6, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.wait4,"ax"
.globl wait4
wait4:
movq $7, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.link,"ax"
.globl link
link:
movq $9, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.unlink,"ax"
.globl unlink
unlink:
movq $10, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kexec,"ax"
.globl kexec
kexec:
movq $11, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.chdir,"ax"
.globl chdir
chdir:
movq $12, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fchdir,"ax"
.globl fchdir
fchdir:
movq $13, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mknod,"ax"
.globl mknod
mknod:
movq $14, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.chmod,"ax"
.globl chmod
chmod:
movq $15, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.chown,"ax"
.globl chown
chown:
movq $16, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.obreak,"ax"
.globl obreak
obreak:
movq $17, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getpid,"ax"
.globl getpid
getpid:
movq $20, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mount,"ax"
.globl mount
mount:
movq $21, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.unmount,"ax"
.globl unmount
unmount:
movq $22, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setuid,"ax"
.globl setuid
setuid:
movq $23, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getuid,"ax"
.globl getuid
getuid:
movq $24, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.geteuid,"ax"
.globl geteuid
geteuid:
movq $25, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ptrace,"ax"
.globl ptrace
ptrace:
movq $26, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.recvmsg,"ax"
.globl recvmsg
recvmsg:
movq $27, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sendmsg,"ax"
.globl sendmsg
sendmsg:
movq $28, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.recvfrom,"ax"
.globl recvfrom
recvfrom:
movq $29, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.accept,"ax"
.globl accept
accept:
movq $30, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getpeername,"ax"
.globl getpeername
getpeername:
movq $31, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getsockname,"ax"
.globl getsockname
getsockname:
movq $32, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.access,"ax"
.globl access
access:
movq $33, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.chflags,"ax"
.globl chflags
chflags:
movq $34, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fchflags,"ax"
.globl fchflags
fchflags:
movq $35, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sync,"ax"
.globl sync
sync:
movq $36, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kill,"ax"
.globl kill
kill:
movq $37, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getppid,"ax"
.globl getppid
getppid:
movq $39, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dup,"ax"
.globl dup
dup:
movq $41, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pipe,"ax"
.globl pipe
pipe:
movq $42, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getegid,"ax"
.globl getegid
getegid:
movq $43, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.profil,"ax"
.globl profil
profil:
movq $44, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ktrace,"ax"
.globl ktrace
ktrace:
movq $45, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getgid,"ax"
.globl getgid
getgid:
movq $47, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getlogin,"ax"
.globl getlogin
getlogin:
movq $49, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setlogin,"ax"
.globl setlogin
setlogin:
movq $50, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.acct,"ax"
.globl acct
acct:
movq $51, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigaltstack,"ax"
.globl sigaltstack
sigaltstack:
movq $53, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ioctl,"ax"
.globl ioctl
ioctl:
movq $54, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.reboot,"ax"
.globl reboot
reboot:
movq $55, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.revoke,"ax"
.globl revoke
revoke:
movq $56, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.symlink,"ax"
.globl symlink
symlink:
movq $57, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.readlink,"ax"
.globl readlink
readlink:
movq $58, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.execve,"ax"
.globl execve
execve:
movq $59, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.umask,"ax"
.globl umask
umask:
movq $60, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.chroot,"ax"
.globl chroot
chroot:
movq $61, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.msync,"ax"
.globl msync
msync:
movq $65, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.vfork,"ax"
.globl vfork
vfork:
movq $66, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sbrk,"ax"
.globl sbrk
sbrk:
movq $69, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sstk,"ax"
.globl sstk
sstk:
movq $70, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ovadvise,"ax"
.globl ovadvise
ovadvise:
movq $72, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.munmap,"ax"
.globl munmap
munmap:
movq $73, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mprotect,"ax"
.globl mprotect
mprotect:
movq $74, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.madvise,"ax"
.globl madvise
madvise:
movq $75, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mincore,"ax"
.globl mincore
mincore:
movq $78, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getgroups,"ax"
.globl getgroups
getgroups:
movq $79, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setgroups,"ax"
.globl setgroups
setgroups:
movq $80, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getpgrp,"ax"
.globl getpgrp
getpgrp:
movq $81, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setpgid,"ax"
.globl setpgid
setpgid:
movq $82, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setitimer,"ax"
.globl setitimer
setitimer:
movq $83, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.swapon,"ax"
.globl swapon
swapon:
movq $85, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getitimer,"ax"
.globl getitimer
getitimer:
movq $86, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getdtablesize,"ax"
.globl getdtablesize
getdtablesize:
movq $89, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dup2,"ax"
.globl dup2
dup2:
movq $90, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fcntl,"ax"
.globl fcntl
fcntl:
movq $92, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.select,"ax"
.globl select
select:
movq $93, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fsync,"ax"
.globl fsync
fsync:
movq $95, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setpriority,"ax"
.globl setpriority
setpriority:
movq $96, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.socket,"ax"
.globl socket
socket:
movq $97, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.connect,"ax"
.globl connect
connect:
movq $98, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.netcontrol,"ax"
.globl netcontrol
netcontrol:
movq $99, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getpriority,"ax"
.globl getpriority
getpriority:
movq $100, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.netabort,"ax"
.globl netabort
netabort:
movq $101, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.netgetsockinfo,"ax"
.globl netgetsockinfo
netgetsockinfo:
movq $102, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.bind,"ax"
.globl bind
bind:
movq $104, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setsockopt,"ax"
.globl setsockopt
setsockopt:
movq $105, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.listen,"ax"
.globl listen
listen:
movq $106, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.socketex,"ax"
.globl socketex
socketex:
movq $113, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.socketclose,"ax"
.globl socketclose
socketclose:
movq $114, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.gettimeofday,"ax"
.globl gettimeofday
gettimeofday:
movq $116, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getrusage,"ax"
.globl getrusage
getrusage:
movq $117, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getsockopt,"ax"
.globl getsockopt
getsockopt:
movq $118, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.readv,"ax"
.globl readv
readv:
movq $120, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.writev,"ax"
.globl writev
writev:
movq $121, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.settimeofday,"ax"
.globl settimeofday
settimeofday:
movq $122, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fchown,"ax"
.globl fchown
fchown:
movq $123, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fchmod,"ax"
.globl fchmod
fchmod:
movq $124, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.netgetiflist,"ax"
.globl netgetiflist
netgetiflist:
movq $125, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setreuid,"ax"
.globl setreuid
setreuid:
movq $126, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setregid,"ax"
.globl setregid
setregid:
movq $127, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rename,"ax"
.globl rename
rename:
movq $128, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.flock,"ax"
.globl flock
flock:
movq $131, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mkfifo,"ax"
.globl mkfifo
mkfifo:
movq $132, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sendto,"ax"
.globl sendto
sendto:
movq $133, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.shutdown,"ax"
.globl shutdown
shutdown:
movq $134, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.socketpair,"ax"
.globl socketpair
socketpair:
movq $135, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mkdir,"ax"
.globl mkdir
mkdir:
movq $136, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rmdir,"ax"
.globl rmdir
rmdir:
movq $137, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.utimes,"ax"
.globl utimes
utimes:
movq $138, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.adjtime,"ax"
.globl adjtime
adjtime:
movq $140, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kqueueex,"ax"
.globl kqueueex
kqueueex:
movq $141, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setsid,"ax"
.globl setsid
setsid:
movq $147, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.quotactl,"ax"
.globl quotactl
quotactl:
movq $148, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lgetfh,"ax"
.globl lgetfh
lgetfh:
movq $160, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getfh,"ax"
.globl getfh
getfh:
movq $161, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sysarch,"ax"
.globl sysarch
sysarch:
movq $165, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rtprio,"ax"
.globl rtprio
rtprio:
movq $166, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.freebsd6_pread,"ax"
.globl freebsd6_pread
freebsd6_pread:
movq $173, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.freebsd6_pwrite,"ax"
.globl freebsd6_pwrite
freebsd6_pwrite:
movq $174, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setfib,"ax"
.globl setfib
setfib:
movq $175, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ntp_adjtime,"ax"
.globl ntp_adjtime
ntp_adjtime:
movq $176, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setgid,"ax"
.globl setgid
setgid:
movq $181, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setegid,"ax"
.globl setegid
setegid:
movq $182, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.seteuid,"ax"
.globl seteuid
seteuid:
movq $183, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.stat,"ax"
.globl stat
stat:
movq $188, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fstat,"ax"
.globl fstat
fstat:
movq $189, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lstat,"ax"
.globl lstat
lstat:
movq $190, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pathconf,"ax"
.globl pathconf
pathconf:
movq $191, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fpathconf,"ax"
.globl fpathconf
fpathconf:
movq $192, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getrlimit,"ax"
.globl getrlimit
getrlimit:
movq $194, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setrlimit,"ax"
.globl setrlimit
setrlimit:
movq $195, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getdirentries,"ax"
.globl getdirentries
getdirentries:
movq $196, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.freebsd6_mmap,"ax"
.globl freebsd6_mmap
freebsd6_mmap:
movq $197, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.freebsd6_lseek,"ax"
.globl freebsd6_lseek
freebsd6_lseek:
movq $199, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.freebsd6_truncate,"ax"
.globl freebsd6_truncate
freebsd6_truncate:
movq $200, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.freebsd6_ftruncate,"ax"
.globl freebsd6_ftruncate
freebsd6_ftruncate:
movq $201, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__sysctl,"ax"
.globl __sysctl
__sysctl:
movq $202, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mlock,"ax"
.globl mlock
mlock:
movq $203, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.munlock,"ax"
.globl munlock
munlock:
movq $204, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.undelete,"ax"
.globl undelete
undelete:
movq $205, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.futimes,"ax"
.globl futimes
futimes:
movq $206, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getpgid,"ax"
.globl getpgid
getpgid:
movq $207, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.poll,"ax"
.globl poll
poll:
movq $209, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.clock_gettime,"ax"
.globl clock_gettime
clock_gettime:
movq $232, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.clock_settime,"ax"
.globl clock_settime
clock_settime:
movq $233, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.clock_getres,"ax"
.globl clock_getres
clock_getres:
movq $234, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ktimer_create,"ax"
.globl ktimer_create
ktimer_create:
movq $235, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ktimer_delete,"ax"
.globl ktimer_delete
ktimer_delete:
movq $236, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ktimer_settime,"ax"
.globl ktimer_settime
ktimer_settime:
movq $237, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ktimer_gettime,"ax"
.globl ktimer_gettime
ktimer_gettime:
movq $238, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ktimer_getoverrun,"ax"
.globl ktimer_getoverrun
ktimer_getoverrun:
movq $239, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.nanosleep,"ax"
.globl nanosleep
nanosleep:
movq $240, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.clock_getcpuclockid2,"ax"
.globl clock_getcpuclockid2
clock_getcpuclockid2:
movq $247, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ntp_gettime,"ax"
.globl ntp_gettime
ntp_gettime:
movq $248, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.minherit,"ax"
.globl minherit
minherit:
movq $250, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rfork,"ax"
.globl rfork
rfork:
movq $251, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.openbsd_poll,"ax"
.globl openbsd_poll
openbsd_poll:
movq $252, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.issetugid,"ax"
.globl issetugid
issetugid:
movq $253, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lchown,"ax"
.globl lchown
lchown:
movq $254, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getdents,"ax"
.globl getdents
getdents:
movq $272, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lchmod,"ax"
.globl lchmod
lchmod:
movq $274, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lutimes,"ax"
.globl lutimes
lutimes:
movq $276, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.nstat,"ax"
.globl nstat
nstat:
movq $278, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.nfstat,"ax"
.globl nfstat
nfstat:
movq $279, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.nlstat,"ax"
.globl nlstat
nlstat:
movq $280, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.preadv,"ax"
.globl preadv
preadv:
movq $289, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pwritev,"ax"
.globl pwritev
pwritev:
movq $290, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fhopen,"ax"
.globl fhopen
fhopen:
movq $298, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fhstat,"ax"
.globl fhstat
fhstat:
movq $299, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.modnext,"ax"
.globl modnext
modnext:
movq $300, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.modstat,"ax"
.globl modstat
modstat:
movq $301, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.modfnext,"ax"
.globl modfnext
modfnext:
movq $302, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.modfind,"ax"
.globl modfind
modfind:
movq $303, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldload,"ax"
.globl kldload
kldload:
movq $304, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldunload,"ax"
.globl kldunload
kldunload:
movq $305, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldfind,"ax"
.globl kldfind
kldfind:
movq $306, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldnext,"ax"
.globl kldnext
kldnext:
movq $307, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldstat,"ax"
.globl kldstat
kldstat:
movq $308, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldfirstmod,"ax"
.globl kldfirstmod
kldfirstmod:
movq $309, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getsid,"ax"
.globl getsid
getsid:
movq $310, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setresuid,"ax"
.globl setresuid
setresuid:
movq $311, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setresgid,"ax"
.globl setresgid
setresgid:
movq $312, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.yield,"ax"
.globl yield
yield:
movq $321, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mlockall,"ax"
.globl mlockall
mlockall:
movq $324, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.munlockall,"ax"
.globl munlockall
munlockall:
movq $325, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__getcwd,"ax"
.globl __getcwd
__getcwd:
movq $326, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_setparam,"ax"
.globl sched_setparam
sched_setparam:
movq $327, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_getparam,"ax"
.globl sched_getparam
sched_getparam:
movq $328, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_setscheduler,"ax"
.globl sched_setscheduler
sched_setscheduler:
movq $329, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_getscheduler,"ax"
.globl sched_getscheduler
sched_getscheduler:
movq $330, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_yield,"ax"
.globl sched_yield
sched_yield:
movq $331, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_get_priority_max,"ax"
.globl sched_get_priority_max
sched_get_priority_max:
movq $332, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_get_priority_min,"ax"
.globl sched_get_priority_min
sched_get_priority_min:
movq $333, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sched_rr_get_interval,"ax"
.globl sched_rr_get_interval
sched_rr_get_interval:
movq $334, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.utrace,"ax"
.globl utrace
utrace:
movq $335, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldsym,"ax"
.globl kldsym
kldsym:
movq $337, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.jail,"ax"
.globl jail
jail:
movq $338, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigprocmask,"ax"
.globl sigprocmask
sigprocmask:
movq $340, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigsuspend,"ax"
.globl sigsuspend
sigsuspend:
movq $341, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigpending,"ax"
.globl sigpending
sigpending:
movq $343, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigtimedwait,"ax"
.globl sigtimedwait
sigtimedwait:
movq $345, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigwaitinfo,"ax"
.globl sigwaitinfo
sigwaitinfo:
movq $346, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_get_file,"ax"
.globl __acl_get_file
__acl_get_file:
movq $347, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_set_file,"ax"
.globl __acl_set_file
__acl_set_file:
movq $348, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_get_fd,"ax"
.globl __acl_get_fd
__acl_get_fd:
movq $349, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_set_fd,"ax"
.globl __acl_set_fd
__acl_set_fd:
movq $350, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_delete_file,"ax"
.globl __acl_delete_file
__acl_delete_file:
movq $351, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_delete_fd,"ax"
.globl __acl_delete_fd
__acl_delete_fd:
movq $352, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_aclcheck_file,"ax"
.globl __acl_aclcheck_file
__acl_aclcheck_file:
movq $353, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_aclcheck_fd,"ax"
.globl __acl_aclcheck_fd
__acl_aclcheck_fd:
movq $354, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattrctl,"ax"
.globl extattrctl
extattrctl:
movq $355, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_set_file,"ax"
.globl extattr_set_file
extattr_set_file:
movq $356, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_get_file,"ax"
.globl extattr_get_file
extattr_get_file:
movq $357, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_delete_file,"ax"
.globl extattr_delete_file
extattr_delete_file:
movq $358, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getresuid,"ax"
.globl getresuid
getresuid:
movq $360, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getresgid,"ax"
.globl getresgid
getresgid:
movq $361, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kqueue,"ax"
.globl kqueue
kqueue:
movq $362, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kevent,"ax"
.globl kevent
kevent:
movq $363, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_set_fd,"ax"
.globl extattr_set_fd
extattr_set_fd:
movq $371, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_get_fd,"ax"
.globl extattr_get_fd
extattr_get_fd:
movq $372, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_delete_fd,"ax"
.globl extattr_delete_fd
extattr_delete_fd:
movq $373, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__setugid,"ax"
.globl __setugid
__setugid:
movq $374, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.eaccess,"ax"
.globl eaccess
eaccess:
movq $376, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.nmount,"ax"
.globl nmount
nmount:
movq $378, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mtypeprotect,"ax"
.globl mtypeprotect
mtypeprotect:
movq $379, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_get_proc,"ax"
.globl __mac_get_proc
__mac_get_proc:
movq $384, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_set_proc,"ax"
.globl __mac_set_proc
__mac_set_proc:
movq $385, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_get_fd,"ax"
.globl __mac_get_fd
__mac_get_fd:
movq $386, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_get_file,"ax"
.globl __mac_get_file
__mac_get_file:
movq $387, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_set_fd,"ax"
.globl __mac_set_fd
__mac_set_fd:
movq $388, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_set_file,"ax"
.globl __mac_set_file
__mac_set_file:
movq $389, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kenv,"ax"
.globl kenv
kenv:
movq $390, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lchflags,"ax"
.globl lchflags
lchflags:
movq $391, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.uuidgen,"ax"
.globl uuidgen
uuidgen:
movq $392, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sendfile,"ax"
.globl sendfile
sendfile:
movq $393, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mac_syscall,"ax"
.globl mac_syscall
mac_syscall:
movq $394, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getfsstat,"ax"
.globl getfsstat
getfsstat:
movq $395, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.statfs,"ax"
.globl statfs
statfs:
movq $396, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fstatfs,"ax"
.globl fstatfs
fstatfs:
movq $397, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fhstatfs,"ax"
.globl fhstatfs
fhstatfs:
movq $398, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_get_pid,"ax"
.globl __mac_get_pid
__mac_get_pid:
movq $409, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_get_link,"ax"
.globl __mac_get_link
__mac_get_link:
movq $410, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_set_link,"ax"
.globl __mac_set_link
__mac_set_link:
movq $411, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_set_link,"ax"
.globl extattr_set_link
extattr_set_link:
movq $412, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_get_link,"ax"
.globl extattr_get_link
extattr_get_link:
movq $413, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_delete_link,"ax"
.globl extattr_delete_link
extattr_delete_link:
movq $414, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__mac_execve,"ax"
.globl __mac_execve
__mac_execve:
movq $415, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigaction,"ax"
.globl sigaction
sigaction:
movq $416, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigreturn,"ax"
.globl sigreturn
sigreturn:
movq $417, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getcontext,"ax"
.globl getcontext
getcontext:
movq $421, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setcontext,"ax"
.globl setcontext
setcontext:
movq $422, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.swapcontext,"ax"
.globl swapcontext
swapcontext:
movq $423, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.swapoff,"ax"
.globl swapoff
swapoff:
movq $424, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_get_link,"ax"
.globl __acl_get_link
__acl_get_link:
movq $425, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_set_link,"ax"
.globl __acl_set_link
__acl_set_link:
movq $426, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_delete_link,"ax"
.globl __acl_delete_link
__acl_delete_link:
movq $427, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.__acl_aclcheck_link,"ax"
.globl __acl_aclcheck_link
__acl_aclcheck_link:
movq $428, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigwait,"ax"
.globl sigwait
sigwait:
movq $429, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_create,"ax"
.globl thr_create
thr_create:
movq $430, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_exit,"ax"
.globl thr_exit
thr_exit:
movq $431, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_self,"ax"
.globl thr_self
thr_self:
movq $432, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_kill,"ax"
.globl thr_kill
thr_kill:
movq $433, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text._umtx_lock,"ax"
.globl _umtx_lock
_umtx_lock:
movq $434, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text._umtx_unlock,"ax"
.globl _umtx_unlock
_umtx_unlock:
movq $435, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.jail_attach,"ax"
.globl jail_attach
jail_attach:
movq $436, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_list_fd,"ax"
.globl extattr_list_fd
extattr_list_fd:
movq $437, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_list_file,"ax"
.globl extattr_list_file
extattr_list_file:
movq $438, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extattr_list_link,"ax"
.globl extattr_list_link
extattr_list_link:
movq $439, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_suspend,"ax"
.globl thr_suspend
thr_suspend:
movq $442, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_wake,"ax"
.globl thr_wake
thr_wake:
movq $443, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.kldunloadf,"ax"
.globl kldunloadf
kldunloadf:
movq $444, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.audit,"ax"
.globl audit
audit:
movq $445, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.auditon,"ax"
.globl auditon
auditon:
movq $446, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getauid,"ax"
.globl getauid
getauid:
movq $447, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setauid,"ax"
.globl setauid
setauid:
movq $448, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getaudit,"ax"
.globl getaudit
getaudit:
movq $449, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setaudit,"ax"
.globl setaudit
setaudit:
movq $450, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getaudit_addr,"ax"
.globl getaudit_addr
getaudit_addr:
movq $451, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setaudit_addr,"ax"
.globl setaudit_addr
setaudit_addr:
movq $452, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.auditctl,"ax"
.globl auditctl
auditctl:
movq $453, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text._umtx_op,"ax"
.globl _umtx_op
_umtx_op:
movq $454, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_new,"ax"
.globl thr_new
thr_new:
movq $455, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sigqueue,"ax"
.globl sigqueue
sigqueue:
movq $456, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.abort2,"ax"
.globl abort2
abort2:
movq $463, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_set_name,"ax"
.globl thr_set_name
thr_set_name:
movq $464, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rtprio_thread,"ax"
.globl rtprio_thread
rtprio_thread:
movq $466, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sctp_peeloff,"ax"
.globl sctp_peeloff
sctp_peeloff:
movq $471, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sctp_generic_sendmsg,"ax"
.globl sctp_generic_sendmsg
sctp_generic_sendmsg:
movq $472, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sctp_generic_sendmsg_iov,"ax"
.globl sctp_generic_sendmsg_iov
sctp_generic_sendmsg_iov:
movq $473, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sctp_generic_recvmsg,"ax"
.globl sctp_generic_recvmsg
sctp_generic_recvmsg:
movq $474, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pread,"ax"
.globl pread
pread:
movq $475, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pwrite,"ax"
.globl pwrite
pwrite:
movq $476, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mmap,"ax"
.globl mmap
mmap:
movq $477, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lseek,"ax"
.globl lseek
lseek:
movq $478, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.truncate,"ax"
.globl truncate
truncate:
movq $479, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ftruncate,"ax"
.globl ftruncate
ftruncate:
movq $480, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_kill2,"ax"
.globl thr_kill2
thr_kill2:
movq $481, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.shm_open,"ax"
.globl shm_open
shm_open:
movq $482, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.shm_unlink,"ax"
.globl shm_unlink
shm_unlink:
movq $483, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cpuset,"ax"
.globl cpuset
cpuset:
movq $484, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cpuset_setid,"ax"
.globl cpuset_setid
cpuset_setid:
movq $485, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cpuset_getid,"ax"
.globl cpuset_getid
cpuset_getid:
movq $486, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cpuset_getaffinity,"ax"
.globl cpuset_getaffinity
cpuset_getaffinity:
movq $487, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cpuset_setaffinity,"ax"
.globl cpuset_setaffinity
cpuset_setaffinity:
movq $488, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.faccessat,"ax"
.globl faccessat
faccessat:
movq $489, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fchmodat,"ax"
.globl fchmodat
fchmodat:
movq $490, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fchownat,"ax"
.globl fchownat
fchownat:
movq $491, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fexecve,"ax"
.globl fexecve
fexecve:
movq $492, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fstatat,"ax"
.globl fstatat
fstatat:
movq $493, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.futimesat,"ax"
.globl futimesat
futimesat:
movq $494, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.linkat,"ax"
.globl linkat
linkat:
movq $495, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mkdirat,"ax"
.globl mkdirat
mkdirat:
movq $496, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mkfifoat,"ax"
.globl mkfifoat
mkfifoat:
movq $497, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mknodat,"ax"
.globl mknodat
mknodat:
movq $498, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.openat,"ax"
.globl openat
openat:
movq $499, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.readlinkat,"ax"
.globl readlinkat
readlinkat:
movq $500, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.renameat,"ax"
.globl renameat
renameat:
movq $501, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.symlinkat,"ax"
.globl symlinkat
symlinkat:
movq $502, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.unlinkat,"ax"
.globl unlinkat
unlinkat:
movq $503, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.posix_openpt,"ax"
.globl posix_openpt
posix_openpt:
movq $504, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.jail_get,"ax"
.globl jail_get
jail_get:
movq $506, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.jail_set,"ax"
.globl jail_set
jail_set:
movq $507, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.jail_remove,"ax"
.globl jail_remove
jail_remove:
movq $508, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.closefrom,"ax"
.globl closefrom
closefrom:
movq $509, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.lpathconf,"ax"
.globl lpathconf
lpathconf:
movq $513, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cap_new,"ax"
.globl cap_new
cap_new:
movq $514, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cap_getrights,"ax"
.globl cap_getrights
cap_getrights:
movq $515, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cap_enter,"ax"
.globl cap_enter
cap_enter:
movq $516, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cap_getmode,"ax"
.globl cap_getmode
cap_getmode:
movq $517, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pdfork,"ax"
.globl pdfork
pdfork:
movq $518, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pdkill,"ax"
.globl pdkill
pdkill:
movq $519, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pdgetpid,"ax"
.globl pdgetpid
pdgetpid:
movq $520, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.pselect,"ax"
.globl pselect
pselect:
movq $522, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.getloginclass,"ax"
.globl getloginclass
getloginclass:
movq $523, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.setloginclass,"ax"
.globl setloginclass
setloginclass:
movq $524, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rctl_get_racct,"ax"
.globl rctl_get_racct
rctl_get_racct:
movq $525, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rctl_get_rules,"ax"
.globl rctl_get_rules
rctl_get_rules:
movq $526, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rctl_get_limits,"ax"
.globl rctl_get_limits
rctl_get_limits:
movq $527, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rctl_add_rule,"ax"
.globl rctl_add_rule
rctl_add_rule:
movq $528, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rctl_remove_rule,"ax"
.globl rctl_remove_rule
rctl_remove_rule:
movq $529, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.posix_fallocate,"ax"
.globl posix_fallocate
posix_fallocate:
movq $530, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.posix_fadvise,"ax"
.globl posix_fadvise
posix_fadvise:
movq $531, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.regmgr_call,"ax"
.globl regmgr_call
regmgr_call:
movq $532, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.jitshm_create,"ax"
.globl jitshm_create
jitshm_create:
movq $533, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.jitshm_alias,"ax"
.globl jitshm_alias
jitshm_alias:
movq $534, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dl_get_list,"ax"
.globl dl_get_list
dl_get_list:
movq $535, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dl_get_info,"ax"
.globl dl_get_info
dl_get_info:
movq $536, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dl_notify_event,"ax"
.globl dl_notify_event
dl_notify_event:
movq $537, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_create,"ax"
.globl evf_create
evf_create:
movq $538, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_delete,"ax"
.globl evf_delete
evf_delete:
movq $539, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_open,"ax"
.globl evf_open
evf_open:
movq $540, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_close,"ax"
.globl evf_close
evf_close:
movq $541, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_wait,"ax"
.globl evf_wait
evf_wait:
movq $542, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_trywait,"ax"
.globl evf_trywait
evf_trywait:
movq $543, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_set,"ax"
.globl evf_set
evf_set:
movq $544, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_clear,"ax"
.globl evf_clear
evf_clear:
movq $545, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.evf_cancel,"ax"
.globl evf_cancel
evf_cancel:
movq $546, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.query_memory_protection,"ax"
.globl query_memory_protection
query_memory_protection:
movq $547, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.batch_map,"ax"
.globl batch_map
batch_map:
movq $548, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_create,"ax"
.globl osem_create
osem_create:
movq $549, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_delete,"ax"
.globl osem_delete
osem_delete:
movq $550, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_open,"ax"
.globl osem_open
osem_open:
movq $551, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_close,"ax"
.globl osem_close
osem_close:
movq $552, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_wait,"ax"
.globl osem_wait
osem_wait:
movq $553, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_trywait,"ax"
.globl osem_trywait
osem_trywait:
movq $554, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_post,"ax"
.globl osem_post
osem_post:
movq $555, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.osem_cancel,"ax"
.globl osem_cancel
osem_cancel:
movq $556, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.namedobj_create,"ax"
.globl namedobj_create
namedobj_create:
movq $557, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.namedobj_delete,"ax"
.globl namedobj_delete
namedobj_delete:
movq $558, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.set_vm_container,"ax"
.globl set_vm_container
set_vm_container:
movq $559, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.debug_init,"ax"
.globl debug_init
debug_init:
movq $560, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.suspend_process,"ax"
.globl suspend_process
suspend_process:
movq $561, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.resume_process,"ax"
.globl resume_process
resume_process:
movq $562, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.opmc_enable,"ax"
.globl opmc_enable
opmc_enable:
movq $563, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.opmc_disable,"ax"
.globl opmc_disable
opmc_disable:
movq $564, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.opmc_set_ctl,"ax"
.globl opmc_set_ctl
opmc_set_ctl:
movq $565, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.opmc_set_ctr,"ax"
.globl opmc_set_ctr
opmc_set_ctr:
movq $566, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.opmc_get_ctr,"ax"
.globl opmc_get_ctr
opmc_get_ctr:
movq $567, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.budget_create,"ax"
.globl budget_create
budget_create:
movq $568, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.budget_delete,"ax"
.globl budget_delete
budget_delete:
movq $569, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.budget_get,"ax"
.globl budget_get
budget_get:
movq $570, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.budget_set,"ax"
.globl budget_set
budget_set:
movq $571, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.virtual_query,"ax"
.globl virtual_query
virtual_query:
movq $572, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mdbg_call,"ax"
.globl mdbg_call
mdbg_call:
movq $573, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sblock_create,"ax"
.globl sblock_create
sblock_create:
movq $574, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sblock_delete,"ax"
.globl sblock_delete
sblock_delete:
movq $575, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sblock_enter,"ax"
.globl sblock_enter
sblock_enter:
movq $576, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sblock_exit,"ax"
.globl sblock_exit
sblock_exit:
movq $577, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sblock_xenter,"ax"
.globl sblock_xenter
sblock_xenter:
movq $578, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sblock_xexit,"ax"
.globl sblock_xexit
sblock_xexit:
movq $579, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.eport_create,"ax"
.globl eport_create
eport_create:
movq $580, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.eport_delete,"ax"
.globl eport_delete
eport_delete:
movq $581, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.eport_trigger,"ax"
.globl eport_trigger
eport_trigger:
movq $582, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.eport_open,"ax"
.globl eport_open
eport_open:
movq $583, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.eport_close,"ax"
.globl eport_close
eport_close:
movq $584, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.is_in_sandbox,"ax"
.globl is_in_sandbox
is_in_sandbox:
movq $585, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dmem_container,"ax"
.globl dmem_container
dmem_container:
movq $586, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_authinfo,"ax"
.globl get_authinfo
get_authinfo:
movq $587, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mname,"ax"
.globl mname
mname:
movq $588, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_dlopen,"ax"
.globl dynlib_dlopen
dynlib_dlopen:
movq $589, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_dlclose,"ax"
.globl dynlib_dlclose
dynlib_dlclose:
movq $590, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_dlsym,"ax"
.globl dynlib_dlsym
dynlib_dlsym:
movq $591, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_list,"ax"
.globl dynlib_get_list
dynlib_get_list:
movq $592, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_info,"ax"
.globl dynlib_get_info
dynlib_get_info:
movq $593, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_load_prx,"ax"
.globl dynlib_load_prx
dynlib_load_prx:
movq $594, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_unload_prx,"ax"
.globl dynlib_unload_prx
dynlib_unload_prx:
movq $595, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_do_copy_relocations,"ax"
.globl dynlib_do_copy_relocations
dynlib_do_copy_relocations:
movq $596, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_prepare_dlclose,"ax"
.globl dynlib_prepare_dlclose
dynlib_prepare_dlclose:
movq $597, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_proc_param,"ax"
.globl dynlib_get_proc_param
dynlib_get_proc_param:
movq $598, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_process_needed_and_relocate,"ax"
.globl dynlib_process_needed_and_relocate
dynlib_process_needed_and_relocate:
movq $599, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.sandbox_path,"ax"
.globl sandbox_path
sandbox_path:
movq $600, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mdbg_service,"ax"
.globl mdbg_service
mdbg_service:
movq $601, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.randomized_path,"ax"
.globl randomized_path
randomized_path:
movq $602, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.rdup,"ax"
.globl rdup
rdup:
movq $603, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dl_get_metadata,"ax"
.globl dl_get_metadata
dl_get_metadata:
movq $604, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.workaround8849,"ax"
.globl workaround8849
workaround8849:
movq $605, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.is_development_mode,"ax"
.globl is_development_mode
is_development_mode:
movq $606, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_self_auth_info,"ax"
.globl get_self_auth_info
get_self_auth_info:
movq $607, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_info_ex,"ax"
.globl dynlib_get_info_ex
dynlib_get_info_ex:
movq $608, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.budget_getid,"ax"
.globl budget_getid
budget_getid:
movq $609, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.budget_get_ptype,"ax"
.globl budget_get_ptype
budget_get_ptype:
movq $610, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_paging_stats_of_all_threads,"ax"
.globl get_paging_stats_of_all_threads
get_paging_stats_of_all_threads:
movq $611, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_proc_type_info,"ax"
.globl get_proc_type_info
get_proc_type_info:
movq $612, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_resident_count,"ax"
.globl get_resident_count
get_resident_count:
movq $613, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.prepare_to_suspend_process,"ax"
.globl prepare_to_suspend_process
prepare_to_suspend_process:
movq $614, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_resident_fmem_count,"ax"
.globl get_resident_fmem_count
get_resident_fmem_count:
movq $615, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_get_name,"ax"
.globl thr_get_name
thr_get_name:
movq $616, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.set_gpo,"ax"
.globl set_gpo
set_gpo:
movq $617, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_paging_stats_of_all_objects,"ax"
.globl get_paging_stats_of_all_objects
get_paging_stats_of_all_objects:
movq $618, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.test_debug_rwmem,"ax"
.globl test_debug_rwmem
test_debug_rwmem:
movq $619, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.free_stack,"ax"
.globl free_stack
free_stack:
movq $620, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.suspend_system,"ax"
.globl suspend_system
suspend_system:
movq $621, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.ipmimgr_call,"ax"
.globl ipmimgr_call
ipmimgr_call:
movq $622, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_gpo,"ax"
.globl get_gpo
get_gpo:
movq $623, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_vm_map_timestamp,"ax"
.globl get_vm_map_timestamp
get_vm_map_timestamp:
movq $624, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.opmc_set_hw,"ax"
.globl opmc_set_hw
opmc_set_hw:
movq $625, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.opmc_get_hw,"ax"
.globl opmc_get_hw
opmc_get_hw:
movq $626, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_cpu_usage_all,"ax"
.globl get_cpu_usage_all
get_cpu_usage_all:
movq $627, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.mmap_dmem,"ax"
.globl mmap_dmem
mmap_dmem:
movq $628, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.physhm_open,"ax"
.globl physhm_open
physhm_open:
movq $629, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.physhm_unlink,"ax"
.globl physhm_unlink
physhm_unlink:
movq $630, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.resume_internal_hdd,"ax"
.globl resume_internal_hdd
resume_internal_hdd:
movq $631, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_suspend_ucontext,"ax"
.globl thr_suspend_ucontext
thr_suspend_ucontext:
movq $632, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_resume_ucontext,"ax"
.globl thr_resume_ucontext
thr_resume_ucontext:
movq $633, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_get_ucontext,"ax"
.globl thr_get_ucontext
thr_get_ucontext:
movq $634, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.thr_set_ucontext,"ax"
.globl thr_set_ucontext
thr_set_ucontext:
movq $635, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.set_timezone_info,"ax"
.globl set_timezone_info
set_timezone_info:
movq $636, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.set_phys_fmem_limit,"ax"
.globl set_phys_fmem_limit
set_phys_fmem_limit:
movq $637, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.utc_to_localtime,"ax"
.globl utc_to_localtime
utc_to_localtime:
movq $638, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.localtime_to_utc,"ax"
.globl localtime_to_utc
localtime_to_utc:
movq $639, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.set_uevt,"ax"
.globl set_uevt
set_uevt:
movq $640, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_cpu_usage_proc,"ax"
.globl get_cpu_usage_proc
get_cpu_usage_proc:
movq $641, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_map_statistics,"ax"
.globl get_map_statistics
get_map_statistics:
movq $642, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.set_chicken_switches,"ax"
.globl set_chicken_switches
set_chicken_switches:
movq $643, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extend_page_table_pool,"ax"
.globl extend_page_table_pool
extend_page_table_pool:
movq $644, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.extend_page_table_pool2,"ax"
.globl extend_page_table_pool2
extend_page_table_pool2:
movq $645, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_kernel_mem_statistics,"ax"
.globl get_kernel_mem_statistics
get_kernel_mem_statistics:
movq $646, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_sdk_compiled_version,"ax"
.globl get_sdk_compiled_version
get_sdk_compiled_version:
movq $647, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.app_state_change,"ax"
.globl app_state_change
app_state_change:
movq $648, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_obj_member,"ax"
.globl dynlib_get_obj_member
dynlib_get_obj_member:
movq $649, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.budget_get_ptype_of_budget,"ax"
.globl budget_get_ptype_of_budget
budget_get_ptype_of_budget:
movq $650, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.prepare_to_resume_process,"ax"
.globl prepare_to_resume_process
prepare_to_resume_process:
movq $651, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.process_terminate,"ax"
.globl process_terminate
process_terminate:
movq $652, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.blockpool_open,"ax"
.globl blockpool_open
blockpool_open:
movq $653, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.blockpool_map,"ax"
.globl blockpool_map
blockpool_map:
movq $654, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.blockpool_unmap,"ax"
.globl blockpool_unmap
blockpool_unmap:
movq $655, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_info_for_libdbg,"ax"
.globl dynlib_get_info_for_libdbg
dynlib_get_info_for_libdbg:
movq $656, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.blockpool_batch,"ax"
.globl blockpool_batch
blockpool_batch:
movq $657, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.fdatasync,"ax"
.globl fdatasync
fdatasync:
movq $658, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_list2,"ax"
.globl dynlib_get_list2
dynlib_get_list2:
movq $659, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_info2,"ax"
.globl dynlib_get_info2
dynlib_get_info2:
movq $660, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_submit,"ax"
.globl aio_submit
aio_submit:
movq $661, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_multi_delete,"ax"
.globl aio_multi_delete
aio_multi_delete:
movq $662, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_multi_wait,"ax"
.globl aio_multi_wait
aio_multi_wait:
movq $663, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_multi_poll,"ax"
.globl aio_multi_poll
aio_multi_poll:
movq $664, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_get_data,"ax"
.globl aio_get_data
aio_get_data:
movq $665, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_multi_cancel,"ax"
.globl aio_multi_cancel
aio_multi_cancel:
movq $666, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_bio_usage_all,"ax"
.globl get_bio_usage_all
get_bio_usage_all:
movq $667, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_create,"ax"
.globl aio_create
aio_create:
movq $668, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_submit_cmd,"ax"
.globl aio_submit_cmd
aio_submit_cmd:
movq $669, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.aio_init,"ax"
.globl aio_init
aio_init:
movq $670, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_page_table_stats,"ax"
.globl get_page_table_stats
get_page_table_stats:
movq $671, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.dynlib_get_list_for_libdbg,"ax"
.globl dynlib_get_list_for_libdbg
dynlib_get_list_for_libdbg:
movq $672, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.blockpool_move,"ax"
.globl blockpool_move
blockpool_move:
movq $673, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.virtual_query_all,"ax"
.globl virtual_query_all
virtual_query_all:
movq $674, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.reserve_2mb_page,"ax"
.globl reserve_2mb_page
reserve_2mb_page:
movq $675, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.cpumode_yield,"ax"
.globl cpumode_yield
cpumode_yield:
movq $676, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.get_phys_page_size,"ax"
.globl get_phys_page_size
get_phys_page_size:
movq $677, %rax
movq %rcx, %r10
syscall
jc set_err
ret
.section .text.set_err,"ax"
set_err:
movl %eax, errno(%rip)
xorq %rax, %rax
decq %rax
ret
.bss
.globl errno
errno: .zero 2
.section .note.GNU-stack,"",@progbits

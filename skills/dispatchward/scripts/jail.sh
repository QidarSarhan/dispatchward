#!/bin/sh
# Run one check on a copy of a folder: no network, no host files, no way back to the original.
# Usage: jail.sh SECONDS[:MEGABYTES] FOLDER PROGRAM [ARGS...]   Needs util-linux, coreutils and python3. Must not run as root.
set -eu
if [ "${1:-}" != --inside ]; then
  [ "$(id -u)" != 0 ] || { echo "jail: refuses to run as root" >&2; exit 125; }
  [ $# -ge 3 ] && [ -d "$2" ] || { echo "usage: jail.sh SECONDS[:MEGABYTES] FOLDER PROGRAM [ARGS...]" >&2; exit 125; }
  me=$(readlink -f "$0"); t=${1%%:*}; mb=512; case $1 in *:*) mb=${1#*:} ;; esac
  case $mb in ''|0*|*[!0-9]*) echo "jail: the size must be a whole number of megabytes" >&2; exit 125 ;; esac
  src=$(readlink -f "$2"); shift 2; cd /
  unshare --user --map-root-user --mount --net --pid --ipc --uts --fork --kill-child -- true || { echo "jail: this system does not allow it (unshare failed); nothing was run" >&2; exit 125; }
  exec timeout --foreground -s KILL "$t" unshare --user --map-root-user --mount --net --pid --ipc --uts --fork --kill-child -- sh "$me" --inside "$src" "$mb" "$@"
fi
fail() { echo "jail: could not build the jail ($1); nothing was run" >&2; exit 125; }
src=$2; mb=$3; shift 3
cd "$src" || fail folder   # stay here: the next mounts may cover its path
mount --make-rprivate / || fail private
mount -t tmpfs -o size=${mb}m,nr_inodes=$((mb * 200)),mode=755 jail /tmp || fail tmpfs
r=/tmp/r; mkdir $r && mount --bind $r $r || fail root
mkdir $r/usr $r/dev $r/tmp $r/old $r/work $r/proc || fail folders
if ! cp -R -P . $r/work/ 2>/tmp/why; then
  head -n 3 /tmp/why >&2 || :
  fail "the copy of the folder: it holds $(du -sm . 2>/dev/null | cut -f1) MB in $(find . 2>/dev/null | wc -l) files and folders, the job allows $mb MB and $((mb * 200)); if it is too large, raise space_mb in the job"
fi
mount --rbind /usr $r/usr && mount -o remount,bind,ro,nosuid,nodev $r/usr || fail usr
# Anything mounted below /usr (WSL puts Windows drivers there) is covered with an empty folder.
awk -v u=$r/usr/ 'index($5, u) == 1 { print $5 }' /proc/self/mountinfo > /tmp/below || fail list
while read -r m; do
  case $m in *\\*) fail "odd mount name" ;; esac
  if [ -d "$m" ]; then mount -t tmpfs -o ro,size=4k jail "$m" || fail cover; else mount --bind /dev/null "$m" || fail cover; fi
done < /tmp/below
for d in bin lib lib64 sbin; do ln -s usr/$d $r/$d || fail links; done
for d in null zero random urandom; do : > $r/dev/$d && mount --bind /dev/$d $r/dev/$d || fail dev; done
mount -t proc -o nosuid,nodev,noexec proc $r/proc || fail proc   # shows only the processes inside the jail
cd $r; pivot_root . old || fail pivot
cd /; umount -l /old || fail detach
cd /work
# A network namespace does not cover vsock, the channel from WSL to Windows. This filter allows only unix, inet, inet6 and netlink sockets.
lock='
import ctypes, os, platform, struct, sys
a = {"x86_64": (0xC000003E, 41, 53), "aarch64": (0xC00000B7, 198, 199)}.get(platform.machine())
if not a: print("jail: unknown processor; nothing was run", file=sys.stderr); sys.exit(125)
S = lambda c, t, f, k: struct.pack("HBBI", c, t, f, k)
LD, EQ, GE, RET, OK, NO = 0x20, 0x15, 0x35, 6, 0x7FFF0000, 0x50000 + 97
f = [S(LD,0,0,4), S(EQ,1,0,a[0]), S(RET,0,0,0x80000000), S(LD,0,0,0), S(GE,9,0,0x40000000), S(EQ,8,0,425), S(EQ,2,0,a[1]), S(EQ,1,0,a[2]), S(RET,0,0,OK),
     S(LD,0,0,16), S(EQ,4,0,1), S(EQ,3,0,2), S(EQ,2,0,10), S(EQ,1,0,16), S(RET,0,0,NO), S(RET,0,0,OK)]
b = ctypes.create_string_buffer(b"".join(f)); prog = ctypes.create_string_buffer(struct.pack("HxxxxxxP", len(f), ctypes.addressof(b)))
if ctypes.CDLL(None, use_errno=True).prctl(22, 2, ctypes.c_ulong(ctypes.addressof(prog)), 0, 0):
    print("jail: could not build the jail (socket filter); nothing was run", file=sys.stderr); sys.exit(125)
os.closerange(3, 65536)
try: os.execvp(sys.argv[1], sys.argv[1:])
except OSError as e: print("jail: cannot start", sys.argv[1], e.strerror, file=sys.stderr); sys.exit(127)
'
exec prlimit --core=0 --nproc=256 --nofile=512 --as=4294967296 setpriv --no-new-privs --inh-caps=-all --ambient-caps=-all --bounding-set=-all \
  env -i PATH=/usr/local/bin:/usr/bin HOME=/tmp LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 python3 -I -S -c "$lock" "$@"

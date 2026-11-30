# make-passthrough.sh FUNCTION-NAMES-FILE > passthrough.c
# For each BASS function (except the three bass-filenames.c handles), a
# tiny function that jumps straight to the real BASS's function.
skip=" BASS_StreamCreateFile BASS_SampleLoad BASS_MusicLoad "
echo '#define _GNU_SOURCE'
echo '#include <dlfcn.h>'
echo 'extern void *sona_bass_real;'
# Only BASS's own functions (not _init and _fini).
grep '^BASS_' "$1" > "$1.bass"
while read -r name; do
  case "$skip" in *" $name "*) continue ;; esac
  echo "__attribute__((visibility(\"hidden\"))) void *sona_fp_$name;"
  echo "__asm__(\".text\\n.globl $name\\n.type $name,@function\\n$name: jmp *sona_fp_$name(%rip)\\n\");"
done < "$1.bass"
echo 'void sona_bass_resolve(void) {'
echo '  if (!sona_bass_real) return;'
while read -r name; do
  case "$skip" in *" $name "*) continue ;; esac
  echo "  sona_fp_$name = dlsym(sona_bass_real, \"$name\");"
done < "$1.bass"
echo '}'

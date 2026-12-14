if ! compgen -G "src/?akefile" >/dev/null; then
    compilation_command=""
    run_command="octave-cli -H -W -q ${src_file}"
fi

export OPENBLAS_NUM_THREADS=1

# Não sobrescreva monitor_max_ms. O RLIMIT_AS do monitor não é compatível com
# os grandes espaços virtuais reservados pelo Octave; o motor define 0 neste
# perfil e o cgroup Docker mantém o limite rígido de memória.

run_tests "$run_command"

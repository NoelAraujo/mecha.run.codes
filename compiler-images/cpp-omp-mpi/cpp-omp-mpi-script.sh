if ! compgen -G "src/?akefile" >/dev/null; then
  compilation_command="mpic++ ${src_file} ${include_flags} -o ${user_bin} -Wall -Wextra -pedantic -O2 -lm -fopenmp"
  if [ "${MPI_IMPL:-openmpi}" = "mpich" ]; then
    run_command="mpirun -n 4 ./${user_bin}"
  else
    run_command="mpirun --oversubscribe -n 4 ./${user_bin}"
  fi
fi

export OMPI_ALLOW_RUN_AS_ROOT=1
export OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1

compile "$compilation_command" "" "" separate-warnings

# Bail if there are any compilation errors
if [ -s "${compilation_error}" ]; then
  exit 1
fi

run_tests "$run_command"

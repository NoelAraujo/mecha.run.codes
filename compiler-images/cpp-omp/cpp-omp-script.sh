if ! compgen -G "src/?akefile" >/dev/null; then
  compilation_command="${CXX:-g++} ${src_file} ${include_flags} -o ${user_bin} -Wall -Wextra -pedantic -O2 -lm -fopenmp"
  run_command="./${user_bin}"
fi

compile "$compilation_command" "" "" separate-warnings

# Bail if there are any compilation errors
if [ -s "${compilation_error}" ]; then
  exit 1
fi

run_tests "$run_command"

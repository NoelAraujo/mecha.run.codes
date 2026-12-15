if ! compgen -G "src/?akefile" >/dev/null; then
    fc_bin="${FC:-gfortran}"
    if ! command -v "${fc_bin}" >/dev/null 2>&1; then
        alt_bin="${fc_bin/flang/flang-new}"
        if command -v "${alt_bin}" >/dev/null 2>&1; then
            fc_bin="${alt_bin}"
        fi
    fi
    compilation_command="${fc_bin} ${src_file} -o ${user_bin} -Wall -lm"
    run_command="./${user_bin}"
fi

compile "$compilation_command"

# Bail if there are any compilation errors
if [ -s "${compilation_error}" ]; then
    exit 1
fi

run_tests "$run_command"

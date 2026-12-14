if ! compgen -G "src/?akefile" >/dev/null; then
    # A student may already have named the file Main.java; copying it onto
    # itself writes to stderr and breaks the engine's log protocol.
    if [ "${src_file}" != "Main.java" ]; then
        cp "./src/${src_file}" ./src/Main.java
    fi
    compilation_command="javac -g Main.java"
    run_command="java Main"
fi

# FIXME: Overriding settings
monitor_max_ms=0 # no memory limit

compile "$compilation_command"

# Bail if there are any compilation errors
if [ -s "${compilation_error}" ]; then
    exit 1
fi

run_tests "$run_command"

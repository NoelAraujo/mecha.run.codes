if compgen -G "test_*/ctest-suite/CMakeLists.txt" >/dev/null; then
  # Cases holding the same suite (one per test group) share a single build.
  # Teacher CMake projects receive the student's source directory through
  # RUNCODES_SUBMISSION_DIR or CES12_SRC. The container has no network:
  # FetchContent is disconnected and a "googletest" dependency resolves to the
  # libraries already compiled in the image (building GoogleTest from source
  # does not fit the compilation memory limit). Builds live in the workspace
  # (/tmp is mounted noexec) and are removed after the tests, before the engine
  # checks the workspace quota.
  export RUNCODES_SUITES_DIR="${RUNCODES_SUITES_DIR:-$PWD/ctest-suites}"
  mkdir -p "${RUNCODES_SUITES_DIR}/googletest"
  # Stands in for a downloaded GoogleTest: same target names, installed libraries.
  cat > "${RUNCODES_SUITES_DIR}/googletest/CMakeLists.txt" <<'GOOGLETEST'
cmake_minimum_required(VERSION 3.24)
project(runcodes_googletest LANGUAGES CXX)
set(CMAKE_FIND_PACKAGE_TARGETS_GLOBAL ON)
find_package(GTest REQUIRED)
foreach(name gtest gtest_main gmock gmock_main)
  if(TARGET GTest::${name} AND NOT TARGET ${name})
    add_library(${name} INTERFACE)
    target_link_libraries(${name} INTERFACE GTest::${name})
  endif()
endforeach()
GOOGLETEST
  : > "${RUNCODES_SUITES_DIR}/suites"
  # Teacher projects may omit enable_testing(), which would hide every test.
  echo 'enable_testing()' > "${RUNCODES_SUITES_DIR}/project.cmake"
  # Code under test shares the test process and could end it successfully. A
  # test group only counts when GoogleTest reaches the end and writes its own
  # report. Discovery runs only list tests and are not checked.
  cat > "${RUNCODES_SUITES_DIR}/launcher.sh" <<'LAUNCHER'
#!/usr/bin/env bash
case " $* " in *" --gtest_list_tests "*) exec "$@" ;; esac
report="$(mktemp -u "$PWD/.gtest-XXXXXXXXXX.xml")"
GTEST_OUTPUT="xml:$report" "$@"
status=$?
if [[ $status -eq 0 && ! -s "$report" ]]; then
  echo "O programa terminou antes de os testes acabarem." >&2
  status=1
fi
rm -f -- "$report"
exit "$status"
LAUNCHER
  chmod +x "${RUNCODES_SUITES_DIR}/launcher.sh"
  for cmake_file in test_*/ctest-suite/CMakeLists.txt; do
    suite="${cmake_file%/CMakeLists.txt}"
    test_id="${suite%/ctest-suite}"
    test_id="${test_id#test_}"
    key="$(cd "$suite" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -c1-16)"
    suite_root="${RUNCODES_SUITES_DIR}/${key}"
    if [ ! -d "$suite_root" ]; then
      mkdir -p "$suite_root"
      # Tests read "../data/..." relative to the build directory.
      [ -d "$suite/data" ] && cp -r "$suite/data" "$suite_root/data"
      printf '%s\t%s\n' "$PWD/$suite" "$suite_root" >> "${RUNCODES_SUITES_DIR}/suites"
    fi
    ctest_build_dirs[$test_id]="$suite_root/build"
    # Test groups are always GoogleTest; older per-case suites may not be.
    group_filter="f_${test_id}"
    [[ -n "${!group_filter:-}" ]] && : > "$suite_root/require-report"
  done
  export RUNCODES_SUBMISSION_SOURCE_FILES="${src_file}"
  export RUNCODES_SUBMISSION_INCLUDE_FLAGS="${include_flags}"
  export RUNCODES_HAS_MAKEFILE="${make_file}"
  cat > "${RUNCODES_SUITES_DIR}/build.sh" <<'BUILD_SCRIPT'
  has_standard_case=false
  for test_dir in ../test_*; do
    [ -d "$test_dir" ] || continue
    if [ ! -f "$test_dir/ctest-suite/CMakeLists.txt" ]; then
      has_standard_case=true
      break
    fi
  done
  if [ "$has_standard_case" = true ]; then
    if [ "$RUNCODES_HAS_MAKEFILE" = true ]; then
      make all
    else
      ${CXX:-g++} ${RUNCODES_SUBMISSION_SOURCE_FILES} ${RUNCODES_SUBMISSION_INCLUDE_FLAGS} -o executable -Wall -Wextra -pedantic -O2 -lm
    fi
  fi
  while IFS=$'\t' read -r suite suite_root; do
    launcher=()
    if [ -f "$suite_root/require-report" ]; then
      launcher=(-DCMAKE_TEST_LAUNCHER="$RUNCODES_SUITES_DIR/launcher.sh")
    fi
    cmake "${launcher[@]}" -S "$suite" -B "$suite_root/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DFETCHCONTENT_SOURCE_DIR_GOOGLETEST="$RUNCODES_SUITES_DIR/googletest" -DCMAKE_PROJECT_INCLUDE="$RUNCODES_SUITES_DIR/project.cmake" -DRUNCODES_SUBMISSION_DIR="$PWD" -DCES12_SRC="$PWD" -Wno-dev
    cmake --build "$suite_root/build" --parallel 1
  done < "$RUNCODES_SUITES_DIR/suites"
BUILD_SCRIPT
  compilation_command="bash -e ${RUNCODES_SUITES_DIR}/build.sh"
  if [[ "${make_file}" == true ]]; then
    run_command='make -s run'
  else
    run_command="./${user_bin}"
  fi
elif ! compgen -G "src/?akefile" >/dev/null; then
  compilation_command="${CXX:-g++} ${src_file} ${include_flags} -o ${user_bin} -Wall -Wextra -pedantic -O2 -lm"
  run_command="./${user_bin}"
fi

export OMPI_ALLOW_RUN_AS_ROOT=1
export OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1

# Large GoogleTest files need more virtual memory to compile than a single
# program. Only this phase is raised; the container's memory limit still applies
# and the tests run under the usual limit.
run_memory_limit="${monitor_max_ms}"
if [[ -n "${RUNCODES_SUITES_DIR:-}" ]]; then
  monitor_max_ms=1073741824
fi
compile "$compilation_command" "" "" separate-warnings
monitor_max_ms="${run_memory_limit}"

# Bail if there are any compilation errors
if [ -s "${compilation_error}" ]; then
  exit 1
fi

run_tests "$run_command"

if [[ -n "${RUNCODES_SUITES_DIR:-}" ]]; then
  rm -rf -- "${RUNCODES_SUITES_DIR}"
fi

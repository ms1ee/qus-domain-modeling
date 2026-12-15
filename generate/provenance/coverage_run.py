"""Read the per-test coverage written by the existing isolated grading process."""
from pathlib import Path


def check_dependencies():
    try:
        import coverage
        import pytest_cov.plugin
    except ImportError as error:
        raise RuntimeError(
            'Level 3 needs coverage and pytest-cov. Install requirements-lmstudio.txt '
            'with the experiment Python interpreter.'
        ) from error


def read_lines(database, source):
    """Exclude collection/import contexts. Missing or incomplete traces allow AST inference."""
    from coverage import CoverageData
    from coverage.exceptions import CoverageException

    if not database.is_file() or database.is_symlink():
        return {}, 'missing'
    data = CoverageData(basename=str(database))
    try:
        data.read()
        # Each grading subprocess runs just one benchmark command.
        data.set_query_contexts([r'\|(setup|run|teardown)$'])
        lines = {}
        for file in sorted(data.measured_files()):
            path = Path(file)
            if path.is_relative_to(source) and path.suffix == '.py':
                hits = data.lines(file)
                if hits:
                    lines[path.relative_to(source).as_posix()] = sorted(hits)
        return lines, 'recorded' if lines else 'empty'
    except (CoverageException, OSError, ValueError):
        return {}, 'unreadable'
    finally:
        data.close()

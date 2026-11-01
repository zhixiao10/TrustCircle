"""Finite local worker with completion receipts; monitoring never retunes the model."""
from datetime import datetime, timezone
import os
import traceback
import unittest

from v616_core import HERE, atomic_json, lock


def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    initial = {'version': 'V61.6', 'worker_pid': os.getpid(), 'started_utc': datetime.now(timezone.utc).isoformat(),
               'attempt': stamp, 'scope': 'Fixed training-only selection; frozen outer comparison once. No outer-driven retuning.'}
    with lock(HERE/'runs'/'worker.lock'):
        def receipt(**fields):
            value = {**initial, 'updated_utc': datetime.now(timezone.utc).isoformat(), **fields}
            atomic_json(HERE/'runs'/'worker.json', value)
            atomic_json(HERE/'runs'/'attempts'/(stamp+'.json'), value)
        receipt(state='software_checks')
        try:
            suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromName(name)
                                       for name in ('test_v616', 'test_v616_revision')])
            result = unittest.TextTestRunner(verbosity=1).run(suite)
            if not result.wasSuccessful():
                receipt(state='failed_software_checks', exit_code=1)
                return 1
            receipt(state='running', software_tests=result.testsRun)
            import run_v616
            code = run_v616.main()
            receipt(state='finished' if code == 0 else 'needs_attention', exit_code=code,
                    software_tests=result.testsRun, finished_utc=datetime.now(timezone.utc).isoformat())
            return code
        except BaseException as error:
            receipt(state='failed', exit_code=1, error=repr(error))
            traceback.print_exc()
            return 1


if __name__ == '__main__':
    raise SystemExit(main())

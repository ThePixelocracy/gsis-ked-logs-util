"""Look up one citizen's grId against the KED pilot environment.

    export KED_USERNAME=... KED_PASSWORD=... KED_AUDIT_UNIT=my-org/my-service
    python examples/basic.py 123456783

Use only an AFM you are authorised to look up (for example a test AFM KED
gave you for the pilot).
"""

import logging
import os
import sys

from gsis_ked_logs_util import PILOT_BASE_URL, KedCitizenDataClient, KedError

logging.basicConfig(level=logging.INFO)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2

    with KedCitizenDataClient(
        base_url=os.environ.get("KED_BASE_URL", PILOT_BASE_URL),
        username=os.environ["KED_USERNAME"],
        password=os.environ["KED_PASSWORD"],
        audit_unit=os.environ["KED_AUDIT_UNIT"],
        on_audit=lambda e: print(
            f"audit: transaction={e.record.transaction_id} "
            f"success={e.success} attempts={e.attempts} status={e.status_code}"
        ),
    ) as ked:
        try:
            result = ked.get_citizen_data(sys.argv[1], user_ip="127.0.0.1")
        except KedError as exc:
            print(f"failed: {exc}")
            return 1

    print(f"grId: {result.gr_id}  (KED callSequenceId: {result.call_sequence_id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

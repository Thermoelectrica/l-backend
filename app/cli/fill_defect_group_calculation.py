"""CLI: calculate defect groups of all DEFECT_REPORT inspection steps of the given plants
and save them to lesiv.defect_group_calculation.

Run from the directory that contains app/:
    python -m app.cli.fill_defect_group_calculation <plant_id> [<plant_id> ...] [--from-date 2024-01-31]

With --from-date only the steps started (inspection_step.started_at) at or after that date are processed.

Safe to run repeatedly: existing calculations are updated. Each plant is saved in its own transaction.
"""

import argparse
import asyncio
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID

from app.constants import DEFAULT_MODIFIED_SINCE
from app.database import close_db_pool, get_db_connection
from app.repositories.defect_group import DefectGroupRepository
from app.repositories.plant import PlantRepository
from app.services.defect_group import determine_defect_group

defect_group_repo = DefectGroupRepository()
plant_repo = PlantRepository()


def parse_from_date(value: str) -> datetime:
    """Parse an ISO date or datetime; a value without a timezone is in UTC"""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value!r}, expected e.g. 2024-01-31")
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def fill_plant(conn, plant_id: UUID, from_date: datetime) -> int:
    """Calculate and save defect groups of DEFECT_REPORT steps started since from_date; returns the number of steps"""
    count = 0
    async with conn.transaction():
        for step_id in await defect_group_repo.get_defect_report_step_ids(conn, plant_id, from_date):
            row = await defect_group_repo.get_input(conn, step_id)
            if row is None:  # deleted since the list was read
                continue
            await defect_group_repo.save_calculation(conn, row["plant_id"], determine_defect_group(row))
            count += 1
    return count


async def run(plant_ids: list[UUID], from_date: datetime) -> int:
    """Process plants one by one; returns the process exit code (1 if some plant was not found)"""
    exit_code = 0
    try:
        async with asynccontextmanager(get_db_connection)() as conn:
            for plant_id in dict.fromkeys(plant_ids):
                if await plant_repo.get_by_id(conn, plant_id) is None:
                    print(f"{plant_id}: plant not found", file=sys.stderr)
                    exit_code = 1
                    continue
                count = await fill_plant(conn, plant_id, from_date)
                print(f"{plant_id}: {count} inspection steps calculated")
    finally:
        await close_db_pool()
    return exit_code


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.fill_defect_group_calculation",
        description="Fill lesiv.defect_group_calculation for all DEFECT_REPORT inspection steps of the given plants",
    )
    parser.add_argument("plant_ids", metavar="plant_id", type=UUID, nargs="+", help="Plant UUID (one or more)")
    parser.add_argument(
        "--from-date",
        "--from_date",
        type=parse_from_date,
        default=DEFAULT_MODIFIED_SINCE,
        help="Only process steps started at or after this ISO date or datetime (UTC if no timezone is given)",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(run(args.plant_ids, args.from_date)))


if __name__ == "__main__":
    main()

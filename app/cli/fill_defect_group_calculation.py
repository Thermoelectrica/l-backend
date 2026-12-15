"""CLI: calculate defect groups of all DEFECT_REPORT inspection steps of the given plants
and save them to lesiv.defect_group_calculation.

Run from the directory that contains app/:
    python -m app.cli.fill_defect_group_calculation <plant_id> [<plant_id> ...]

Safe to run repeatedly: existing calculations are updated. Each plant is saved in its own transaction.
"""

import argparse
import asyncio
import sys
from contextlib import asynccontextmanager
from uuid import UUID

from app.database import close_db_pool, get_db_connection
from app.repositories.defect_group import DefectGroupRepository
from app.repositories.plant import PlantRepository
from app.services.defect_group import determine_defect_group

defect_group_repo = DefectGroupRepository()
plant_repo = PlantRepository()


async def fill_plant(conn, plant_id: UUID) -> int:
    """Calculate and save defect groups of all DEFECT_REPORT steps of a plant; returns the number of steps"""
    count = 0
    async with conn.transaction():
        for step_id in await defect_group_repo.get_defect_report_step_ids(conn, plant_id):
            row = await defect_group_repo.get_input(conn, step_id)
            if row is None:  # deleted since the list was read
                continue
            await defect_group_repo.save_calculation(conn, row["plant_id"], determine_defect_group(row))
            count += 1
    return count


async def run(plant_ids: list[UUID]) -> int:
    """Process plants one by one; returns the process exit code (1 if some plant was not found)"""
    exit_code = 0
    try:
        async with asynccontextmanager(get_db_connection)() as conn:
            for plant_id in dict.fromkeys(plant_ids):
                if await plant_repo.get_by_id(conn, plant_id) is None:
                    print(f"{plant_id}: plant not found", file=sys.stderr)
                    exit_code = 1
                    continue
                count = await fill_plant(conn, plant_id)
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
    args = parser.parse_args()
    sys.exit(asyncio.run(run(args.plant_ids)))


if __name__ == "__main__":
    main()

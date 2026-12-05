"""How a pipeline step reports an error, and which errors it retries."""

from collections.abc import Generator
from contextlib import contextmanager

import dagster as dg
import duckdb
from dagster_dbt.errors import DagsterDbtCliRuntimeError

MAX_RETRIES = 3
SECONDS_BETWEEN_RETRIES = 2

StepContext = dg.AssetExecutionContext | dg.AssetCheckExecutionContext


def step_failure(context: StepContext, step: str, check: str, reason: object) -> dg.Failure:
    """Log why a step failed, and return the failure to raise"""
    failure = f"merchant={context.partition_key} step={step} failed: {reason}"
    context.log.error(failure)
    return dg.Failure(
        description=failure,
        metadata={"merchant_id": context.partition_key, "step": step, "check": check},
    )


@contextmanager
def reporting_errors(context: StepContext, step: str, check: str = "database_error") -> Generator[None, None, None]:
    """Log whatever stops a step. Retry file and database access errors, and fail at once on other dbt or
    DuckDB errors, naming `check`
    """
    try:
        yield
    except dg.Failure as error:
        context.log.error(error.description)
        raise
    except (OSError, duckdb.IOException) as error:
        failure = step_failure(context, step, "file_or_database_access", error)
        if context.retry_number < MAX_RETRIES:
            raise dg.RetryRequested(max_retries=MAX_RETRIES, seconds_to_wait=SECONDS_BETWEEN_RETRIES) from error
        raise failure from error
    except (duckdb.Error, DagsterDbtCliRuntimeError) as error:
        raise step_failure(context, step, check, error) from error

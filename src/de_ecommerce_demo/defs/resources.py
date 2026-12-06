import dagster as dg

from de_ecommerce_demo.project import DATA_ROOT


class DataRoot(dg.ConfigurableResource):
    """Folder holding the deliveries and every pipeline output.

    Override it to run the pipeline against a temporary copy of the data.
    """

    path: str = str(DATA_ROOT)


@dg.definitions
def resources() -> dg.Definitions:
    return dg.Definitions(resources={"data_root": DataRoot()})

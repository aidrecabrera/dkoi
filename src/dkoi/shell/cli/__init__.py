# the import order of the command modules is the order of the commands in dkoi --help
from dkoi.shell.cli import info, authoring, simulation, contracts, serve, export  # noqa: F401
from dkoi.shell.cli.root import app, load_plugins, plugins_preloaded


def entrypoint() -> None:
    load_plugins()  # before the command line is parsed, so dkoi export NAME finds exporter plugins
    plugins_preloaded.append(True)
    app()

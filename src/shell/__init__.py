from dkoi._compat import alias_package, package_getattr

alias_package(__name__, "dkoi.shell")
__getattr__ = package_getattr("dkoi.shell")

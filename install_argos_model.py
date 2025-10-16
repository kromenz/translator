import argostranslate.package, sys
fname = "translate-en_pt-1_9.argosmodel"
if len(sys.argv) > 1:
    fname = sys.argv[1]
argostranslate.package.install_from_path(fname)
print("Installed", fname)

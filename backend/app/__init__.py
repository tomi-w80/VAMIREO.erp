from app.changelog import read_version

#: Versionsnummer – einzige Quelle ist die Datei ``VERSION`` (TA-V01, HL-003)
__version__ = read_version()

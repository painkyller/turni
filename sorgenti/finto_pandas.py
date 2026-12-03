"""Usato solo dentro Turni.exe (runtime hook di PyInstaller).

OR-Tools importa pandas solo per funzioni che il programma non usa: al suo posto si mette
questo modulo vuoto, cosi pandas (circa 40 MB con le sue dipendenze) non entra nell'exe.
"""
import sys
import types

if "pandas" not in sys.modules:
    finto = types.ModuleType("pandas")

    class Index:
        pass

    class Series:
        pass

    finto.Index, finto.Series = Index, Series
    sys.modules["pandas"] = finto

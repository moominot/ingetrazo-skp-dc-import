# Extensions retirades d'IngeTrazo: components dinàmics i .skp

Dues extensions **retirades**, perquè IngeTrazo 0.6.6 ja ho fa: `dc_tools/` (components dinàmics) i `skp_dc_import/` (importar i exportar .skp). La **Biblioteca** (`asset_manager`) és a `moominot/ingetrazo-asset-library`: no la torneu a afegir aquí. Render Studio és a `moominot/ingetrazo-render-studio`.

No esborreu cap publicació (*release*) ni els `.zip` de `releases/`: són l'única via per a versions antigues, i hi ha catàlegs que hi enllacen.

## Com treballar amb l'usuari

- Escriu en **català**; respon sempre en català.
- Sovint no és davant l'ordinador: **ensenya captures** del que fas i digues si són de dins o de fora del programa.
- Digues clarament què **no** has comprovat.
- **No treguis botons ni funcions sense consultar-ho.**
- Commit, push, versions i *pull requests* cap a altres repositoris: només quan ho demani (en una sessió al núvol, la feina va a la branca de la sessió).
- El repositori és **públic**: cap dada personal, nom de client, camí de l'ordinador ni model real de l'usuari.

## Abans de tocar res

1. Llegeix la **guia d'estil**: `docs/estil/GUIA.md` del repositori de Render Studio (obligatòria per a qualsevol canvi d'interfície; no autoritza a redissenyar res que no s'hagi demanat).
2. Llegeix [docs/estat/PENDENT.md](docs/estat/PENDENT.md).

## Notes

- [docs/estat/NOTES-TECNIQUES.md](docs/estat/NOTES-TECNIQUES.md): el que se sap dels .skp, els components dinàmics, les caigudes i els models grans. Llegeix-ho abans de tocar `dc_tools` o `skp_dc_import`.
- Moltes proves de `tests_su/` comparen amb bolcats del programa original que **no** són al repositori.

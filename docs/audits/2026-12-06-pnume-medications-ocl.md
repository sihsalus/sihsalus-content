# Cotejo de medicamentos del PNUME con OCL

El 6 de diciembre de 2026 se consultó el OCL institucional con acceso autenticado de lectura y se comparó la lista complementaria de VIH/SIDA y hepatitis con el catálogo empaquetado. La revisión usa `sihsalus-content` `1.25.43`, commit `d7c17c6a218d2b3c72268f2ef5240c82a310692f`. Las decisiones de incorporación siguen pendientes de Farmacia del Hospital Santa Clotilde.

## Versiones verificadas

- `SIHSALUS/medicamentos` tiene una sola versión publicada, `2026-06-30`, y una rama de trabajo `HEAD`. En los dos estados, la búsqueda por daclatasvir devolvió cero resultados y la de sofosbuvir devolvió el concepto `813` de sofosbuvir y velpatasvir. [Versión institucional](https://api.gidis-terminology.duckdns.org/orgs/SIHSALUS/sources/medicamentos/2026-06-30/)
- El ZIP combinado oficial y los dos ZIP de `configuration/ocl/` contienen los mismos **1.001 conceptos y 17 mappings**, con igualdad de cada registro y del orden de ambos conjuntos. Los tres declaran `released: true` y la misma versión. El SHA-256 del ZIP combinado es `94d56b94fe320ccb869998f760a798d6ac156786bd076bd9e2df79888f892359`.
- Las versiones fijadas de las 18 fuentes del paquete figuran como publicadas en OCL. La diferencia detectada respecto de la versión publicada más reciente fue `SIHSALUS/diagnosis` `2026-11-20-01`, que ya se prepara en el [PR #281](https://github.com/sihsalus/sihsalus-content/pull/281).

## Cotejo de presentaciones

Exa localizó la resolución `929-2026/MINSA`, publicada el 18 de octubre de 2026. Se verificaron las páginas 4 a 6 del anexo en el PDF descargado del MINSA, con SHA-256 `0dc37e9a25438bdcb7e3db276e31031a5f7c244e373bc166c049ccb63e926999`. La búsqueda local comparó los ingredientes declarados y revisó la concentración y la forma de las coincidencias en los CSV de medicamentos y el export OCL publicado. [Resolución y anexo](https://www.gob.pe/institucion/minsa/normas-legales/8735090-929-2026-minsa)

| Presentación del anexo | Resultado del cotejo con el paquete |
| --- | --- |
| Dolutegravir 10 mg, tableta dispersable | Existe el concepto `812` y la presentación `38785` de 50 mg. La presentación dispersable de 10 mg queda pendiente. |
| Lamivudina/dolutegravir 300/50 mg, tableta | La búsqueda solo encontró la combinación triple que también contiene tenofovir. La combinación de dos principios activos queda pendiente. |
| Darunavir/ritonavir 600/100 mg, tableta | Sin coincidencia para la combinación. |
| Sofosbuvir/daclatasvir 400/60 mg, tableta | Sin coincidencia para la combinación en el paquete ni en la búsqueda del OCL institucional. |
| Tenofovir alafenamida 25 mg, tableta | Sin coincidencia por denominación y concentración. |
| Tenofovir alafenamida/emtricitabina 25/200 mg, tableta | El CSV contiene tenofovir/emtricitabina en otra concentración. Queda pendiente cotejar la combinación con alafenamida. |
| Lamivudina/tenofovir disoproxilo fumarato/dolutegravir 300/300/50 mg, tableta | La fila `41842` coincide en composición nominal, concentración y forma. El nombre empaquetado dice «tenofovir». La identidad de la sal requiere cotejo con la ficha SISMED. El anexo amplía la indicación de uso de esta combinación. |
| Abacavir/lamivudina/dolutegravir 60/30/5 mg, tableta dispersable | Sin coincidencia para la combinación triple y la forma indicadas. |

La ficha de homologación de junio de 2026 usa «tenofovir» en la denominación del bien y «tenofovir disoproxilo fumarato» en la denominación técnica y la concentración de la tableta de 50/300/300 mg. La ficha respalda la comparación por presentación. La correspondencia con el código `41842` queda pendiente del catálogo SISMED. [Ficha de homologación](https://cdn.www.gob.pe/uploads/document/file/10208180/3663807-dolutegravir-lamivudina-tenofovir-50-mg-300-mg-300-mg-tableta-v-01-fecha-de-publicacion-19-06-2026.pdf?v=1782409510)

## Decisiones pendientes

Farmacia debe confirmar el petitorio institucional y la identidad de cada presentación con su código SISMED o fuente equivalente. Con esas decisiones, Terminología puede preparar una nueva versión en OCL, conservar los UUID existentes y publicar el export aprobado. El paquete podrá incorporar ese export y los CSV correspondientes con los validadores y los ensayos nativos de instalación y actualización.

Esta revisión actualiza la evidencia de procedencia. La versión del paquete queda en `1.25.43` y la del catálogo de medicamentos en `2026-06-30`.

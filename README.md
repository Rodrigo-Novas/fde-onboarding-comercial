# Motor LLM de onboarding comercial

Preentrega 2 · Rodrigo Novas. El BD puede convertir una nota autorizada de reunión en un borrador para Salesforce. Cada acuerdo y próximo paso se puede contrastar con el fragmento original. Sales, Compliance y Legales también pueden pedir orientación sobre el proceso. El BD conserva la aprobación antes de cualquier carga en el CRM.

## Ejecutar desde un clon limpio

Requiere Python 3.12, acceso a la API de OpenAI y una clave con acceso a GPT-6 Luna.

```sh
git clone https://github.com/Rodrigo-Novas/fde-onboarding-comercial.git
cd fde-onboarding-comercial
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Completá `OPENAI_API_KEY` en `.env` o exportala en la terminal. El archivo local está excluido de Git. Para consultar por una práctica general ejecutá `python src/motor.py`. Para preparar un borrador con una nota sintética usá este ejemplo.

```sh
python src/motor.py --rol sales --id-oportunidad OP-1043 \
  --consulta "Prepará el borrador para Salesforce de esta reunión." \
  --nota-autorizada "Acuerdo: piloto de dos semanas. Próximo paso: enviar el checklist del sandbox."
```

Los roles son demostrativos. Usá extractos autorizados y minimizados. El motor solo devuelve propuestas. Las consultas generales también funcionan sin nota ni identificador.

## Medir y reproducir la evidencia

```sh
mkdir -p evidencia
python src/motor.py --medir > evidencia/mediciones.json
python src/motor.py --rol ventas > evidencia/error.json
python -m unittest discover -s pruebas -v
```

El primer comando de Python corre los cinco casos en orden e imprime JSON con entradas, resultados, latencias, consumo, promedios y exactitud. Incluye dos reuniones con referencia, una petición reservada, una ambigua y una ajena al onboarding. El ejemplo con rol inválido termina con código 1 y detalla el campo. Un lote con errores también termina con código 1 y conserva el JSON de resultados. Las pruebas de regresión usan un proveedor controlado y el SDK con transporte local.

Para regenerar el PDF en macOS con las herramientas de línea de comandos de Xcode, ejecutá `swift scripts/informe.swift` en la raíz después de generar la evidencia. El informe lee los resultados y el estado de Git en ese momento. Si se publica la versión, el enlace de revisión es [la etiqueta pe2](https://github.com/Rodrigo-Novas/fde-onboarding-comercial/tree/pe2).

## Contrato y arquitectura hexagonal

| Componente | Responsabilidad |
| --- | --- |
| `src/motor.py` | Adaptador de entrada CLI y composición. Carga configuración y conecta el caso de uso con el proveedor. |
| `src/onboarding/domain/models.py` | Contratos Pydantic estrictos, enums y consistencia entre estado, borrador, cita y revisión. |
| `src/onboarding/domain/ports.py` | Puerto `ModeloLenguaje` y tipos de respuesta, consumo y error independientes del SDK. |
| `src/onboarding/application/` | Caso de uso, plantilla de sistema, reintento y medición del lote. |
| `src/onboarding/infrastructure/openai_llm.py` | Adaptador OpenAI Responses, lectura de usage, precios y traducción de errores. |

`Entrada` acepta `rol` y `consulta` (5–800 caracteres). Una `nota_autorizada` (10–1500) exige rol `sales` y un `id_oportunidad` como `OP-1043`. `Salida` exige `estado`, `respuesta` (10–600), `requiere_humano` y `borrador`. Para estado `borrador`, ambos campos del objeto son obligatorios y admiten null si falta evidencia. Cada valor sugerido debe aparecer literalmente en la nota y tener entre 3 y 300 caracteres. Los otros estados exigen `borrador: null`. Una sugerencia, una consulta restringida o una sin evidencia requiere intervención humana.

El adaptador envía a OpenAI el esquema JSON de `Salida` en modo estricto. Pydantic verifica también las reglas que dependen de la nota original. Un JSON inválido identifica la raíz con `$`. Una regla de campo indica su ruta. Se registra el error y se concede una segunda respuesta con los campos a corregir. Un rechazo explícito o un error de API termina el intento. Ante HTTP 400, la CLI muestra el motivo y, si OpenAI lo identifica, el parámetro rechazado. El SDK tiene los reintentos automáticos desactivados.

## Costos y KPI

Modelo `gpt-6-luna` con servicio estándar y razonamiento desactivado. USD por millón de tokens: entrada normal 0,10; lectura de caché 0,01; escritura de caché 0,125; salida 0,50. El adaptador resta lecturas y escrituras de la entrada total antes de aplicar las tarifas. [Precios oficiales del modelo](https://developers.openai.com/api/docs/models/gpt-6-luna)

La latencia por consulta incluye todos los intentos y la validación. El consumo incluye las respuestas rechazadas por Pydantic. Si falta usage por un fallo, el total queda en null y se conserva cualquier uso previo confirmado. La media de latencia incluye todas las filas, incluso errores. La media de costo y tokens exige consumo conocido en las cinco.

La ficha AS-IS / TO-BE fija la exactitud de campos sugeridos en **≥95 %**. Se divide la cantidad de campos propuestos que coinciden con la referencia por la cantidad de campos sugeridos. La referencia del lote se fija antes de llamar al modelo y solo se usa al evaluar. Se informa también cuántos de los tres campos con dato esperado fueron recuperados correctamente. La meta de negocio es **90 %** de reuniones completas y validadas en Salesforce en **≤48 horas**, al cabo de **90 días** de piloto. Evaluarla requiere datos del CRM y revisión del BD.

## PE3 · RAG con permisos por rol

Instalá las dependencias del repositorio en el mismo entorno de PE2. La primera ingesta descarga MiniLM; las siguientes usan la copia local. En macOS se lee el PDF con PDFKit. En otros sistemas se usa pypdf. El informe se exporta en macOS.

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/rag.py ingestar
.venv/bin/python src/rag.py buscar --rol sales --consulta '¿Qué significa el código API-Q7X9 del catálogo comercial?'
.venv/bin/python src/rag.py responder --rol sales --consulta '¿Qué contiene el historial de reuniones de la bitácora?'
```

`ingestar(carpeta)` lee el manifiesto y devuelve la colección de ChromaDB. La colección por defecto utiliza ventanas de 430 caracteres y solape de 60. Una firma del contenido, secciones y permisos identifica cada versión; el archivo `.chroma/activa` se reemplaza al completar la ingesta. Si se revoca un permiso, ejecutá la ingesta antes de atender nuevas consultas con la nueva política. Cada ejecución de la CLI abre la colección vigente.

El puerto `Indice` ofrece la rama vectorial y el corpus autorizado. El adaptador Chroma exige el filtro de rol en ambas llamadas a la base. `RAG.buscar(consulta, usuario, k)` combina similitud coseno y BM25 mediante Reciprocal Rank Fusion. Conserva el identificador completo como término y prioriza su coincidencia literal. Para comparar con la base vectorial agregá `--solo-vectorial` a `buscar`.

`RAG.responder(entrada)` recibe una `Entrada` de PE2 y devuelve `SalidaRAG`, que amplía `Salida` con documento, sección, ID y cita de cada fuente. Una definición inequívoca se toma de la ficha exacta. Para preguntas abiertas se reutilizan el puerto del modelo, el adaptador OpenAI y la variable `OPENAI_API_KEY` de PE2. El modelo selecciona citas textuales y la aplicación verifica su pertenencia a la recuperación. La ausencia de evidencia produce `requiere_humano=true` y `fuentes=[]`. La CLI representa identidades de demostración; la aplicación desplegada deberá obtener el rol de una identidad autenticada.

### Corpus y evidencia de PE3

El manifiesto en `docs/rag/manifest.json` indexa la página 5 de la ficha AS-IS / TO-BE; sus otras páginas quedan fuera de la colección. Las fichas de flujo, reuniones, Nosis y contrato adaptan las páginas 2, 4 y 9. Las referencias de expediente, cláusula, nota y códigos de catálogo son ejemplos sintéticos del caso. Cada ficha tiene su propia lista de roles. El juego de diez preguntas y documentos esperados está en `docs/preguntas_pe3.json`. Las consultas restringidas conservan el documento esperado para poder detectar fugas.

```sh
.venv/bin/python scripts/evaluar_pe3.py && swift scripts/informe_pe3.swift
```

Para mostrar en el PDF la respuesta a una pregunta abierta con citas seleccionadas por OpenAI, agregá `--con-openai` al comando de Python. Sin ese argumento se captura la definición exacta desde la ficha.

Este comando mide las ventanas 220/25 y 430/60 en **ChromaDB con MiniLM**, ejecuta la CLI de ingesta, captura una respuesta con cita y una abstención y corre los tests contra Chroma. Guarda resultados y rankings completos en `evidencia/pe3.json` y genera `rfc-prd/FDE_PE3_Novas_Rodrigo.pdf`. El acierto top-3 se calcula sobre las seis preguntas respondibles; las cuatro restantes miden abstención y las dos restringidas también miden ausencia de fugas. Para ejecutar solo los tests de permisos, usá `.venv/bin/python -m unittest discover -s pruebas -p test_permisos_pe3.py -v`.

El diagnóstico independiente en macOS se reproduce con `.venv/bin/python scripts/diagnostico_pe3.py`. Reutiliza el mismo corpus, filtros, casos de uso y tests con una colección de referencia en SQLite y embeddings de oración de Apple en español. Sus resultados quedan en `evidencia/pe3-referencia.json`. El generador da prioridad a la evidencia de Chroma y rotula el backend utilizado en el PDF.

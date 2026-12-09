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

## PE4 · Agente supervisado de onboarding

Instalá las dependencias con `.venv/bin/python -m pip install -r requirements.txt` y ejecutá la ingesta de PE3. Esta CLI local está pensada para macOS o Linux. El cliente MCP abre un proceso servidor por stdio y negocia MCP 2025-06-18 mediante JSON-RPC. El servidor publica los esquemas Pydantic de lectura y escritura por `tools/list`. Los datos del cliente son ficticios.

```sh
.venv/bin/python src/cliente_mcp.py
.venv/bin/python src/agente.py consultar --thread-id lectura --consulta '¿Cuál es el seguimiento de OP-1043?'
.venv/bin/python src/agente.py consultar --thread-id doc --consulta '¿Qué significa el código ZK-4821 del catálogo comercial?'
.venv/bin/python src/agente.py consultar --thread-id propuesta --consulta 'Registrá seguimiento en OP-1043: Enviar checklist del sandbox'
.venv/bin/python src/agente.py ver --thread-id propuesta
.venv/bin/python src/agente.py retomar --thread-id propuesta --decision aprobar
```

Para denegar una propuesta pendiente usá `--decision rechazar`. El comando `ver` muestra los parámetros en pausa, los mensajes y la traza. Otra consulta en un hilo terminado conserva el historial y reinicia el presupuesto del nuevo turno. Si un proceso se corta mientras hay un nodo ejecutable, `continuar --thread-id HILO` recupera el checkpoint. Cada hilo conserva la identidad y el rol con los que se inició. `--usuario`, `--rol` y `--datos` son opciones anteriores al subcomando. Para producción la identidad del operador debe provenir de autenticación; en este piloto el acceso al sistema de archivos y a la CLI es de confianza.

Los cuatro nodos son **decidir**, **ejecutar_herramienta**, **pedir_aprobacion** y **responder**. Las intenciones explícitas se interpretan localmente. Para otras formulaciones, con `OPENAI_API_KEY`, el planificador de GPT-6 Luna recibe el historial reciente, el catálogo de herramientas disponibles y un contrato de plan tipado. Las consultas documentales pasan por el RAG de PE3 con el rol del usuario. Las preguntas abiertas pueden requerir OpenAI para seleccionar citas. La política de aprobación y el presupuesto del grafo se aplican a ambos modos de planificación.

Cada paso corresponde a una llamada de herramienta. El valor predeterminado es tres y se configura por consulta con `--max-pasos` (1–30). El agente vuelve a decidir después de cada consulta al sistema. Si una operación requiere más pasos de los disponibles, responde con las lecturas completadas. Los checkpoints se guardan en `.agente/checkpoints.sqlite`; el CRM y sus decisiones, en `.agente/crm.sqlite`. Sales puede leer y proponer cambios. Una aprobación vincula usuario, oportunidad, versión previa, texto y operación. El servidor comprueba esa autorización y actualiza dato y comprobante en la misma transacción. Una repetición devuelve el comprobante guardado. Las decisiones se registran por un puerto privado del supervisor que el servidor MCP no publica.

### Reproducir la entrega

```sh
.venv/bin/python scripts/evaluar_pe4.py
swift scripts/informe_pe4.swift
```

El evaluador solicita las dos decisiones en la terminal y verifica que haya una aprobación y un rechazo. Cada ejecución crea un CRM aislado bajo `evidencia/`, preserva las bases y captura las trazas reales. Cada consulta, inspección y reanudación corre en un proceso distinto. Para reproducir las decisiones de la entrega ya confirmadas sobre datos de prueba usá `--decision-1043 aprobar --decision-2091 rechazar`. El informe lee `evidencia/pe4.json`. La definición Mermaid exportada directamente por LangGraph se guarda en `docs/agente_pe4.mmd`. Para ejecutar las pruebas específicas de validación MCP, permisos, concurrencia optimista y repetición de operaciones, usá `.venv/bin/python -m unittest discover -s pruebas -p test_agente_pe4.py -v`.

## PE5 · Integración con el CRM del cliente

El MCP conserva los nombres, esquemas y respuestas de las dos herramientas de PE4. El adaptador `LegacyHTTP` consume un servicio HTTP que simula la exportación histórica de oportunidades de Salesforce. Pydantic normaliza los campos de lectura. El servicio emite tokens OAuth2 opacos con dos clientes confidenciales distintos. Cada cliente puede pedir únicamente su scope. El servicio de escritura sigue verificando el usuario, la versión, el contenido aprobado y la clave de operación mediante la bitácora del supervisor de PE4. En esta simulación el supervisor y el servicio legacy comparten la bitácora SQLite en el directorio de datos.

### Ejecutar el canal por HTTP

Desde la raíz, instalá las dependencias con `.venv/bin/python -m pip install -r requirements.txt`. En una terminal ejecutá el servidor y, en otra, enviá el ejemplo de WhatsApp.

```sh
.venv/bin/python src/integracion.py servir
```

```sh
.venv/bin/python src/integracion.py ejemplo
```

El ejemplo envía un mensaje de texto sintético, con el mismo ID cada vez para probar la deduplicación. El servidor de desarrollo escucha en `127.0.0.1:8765`; la cola y el receptor de prueba están en `.agente/canal.sqlite`. Para consultar las respuestas entregadas, ejecutá `sqlite3 .agente/canal.sqlite 'SELECT evento, destinatario, texto FROM envios;'`. Ambos comandos aceptan `--datos` y `--puerto`. El directorio crea credenciales aleatorias con permisos de propietario. Las claves, tokens y bases de desarrollo están fuera de Git. El formato del mensaje sigue la [colección oficial de WhatsApp Cloud API de Meta](https://www.postman.com/meta/whatsapp-business-platform/documentation/wlk6lh4/whatsapp-cloud-api).

El trabajador de la cola usa el agente y el MCP en sus propios procesos. En modo servidor consume el legacy por TCP. Para usar también TCP desde la CLI independiente de PE4, exportá `PE5_LEGACY_URL=http://127.0.0.1:8765` y usá el mismo directorio de datos que el servidor. Sin esa variable, el MCP usa los mismos endpoints y controles mediante el transporte WSGI local. El receptor de salida es un servidor de prueba y registra los envíos en SQLite. El directorio de identidades incluye solo un número ficticio vinculado a Sales; el SSO empresarial es una propuesta de diseño.

### Evidencia y reproducción

```sh
.venv/bin/python scripts/evaluar_pe5.py && swift scripts/informe_pe5.swift
```

El evaluador usa un directorio temporal, ejecuta pytest y captura el dato crudo y limpio, dos entregas del mismo evento, el resultado del agente, el envío confirmado y el fallo acotado del CRM. Por defecto ejercita las aplicaciones WSGI en proceso; para medir sobre un socket local usá `scripts/evaluar_pe5.py --tcp`. El JSON de evidencia queda en `evidencia/pe5.json` y el informe en `rfc-prd/FDE_PE5_Novas_Rodrigo.pdf`.

La firma `X-Hub-Signature-256` se verifica sobre los bytes recibidos. Cada mensaje de texto se valida antes de encolar el lote completo; se admite un desfase de hasta 300 segundos. Un índice único sobre `messages[].id` deduplica reentregas. El worker guarda la respuesta antes de enviarla; el hilo por evento y la clave idempotente del receptor permiten recuperar un trabajo interrumpido. Un fallo del CRM se comunica tras un máximo de tres intentos, con timeout de red de dos segundos por fase de I/O. Los fallos transitorios de envío tienen tres intentos de entrega y luego quedan registrados como `fallido`. El pedido de una escritura llega a la pausa de PE4; la decisión se sigue tomando en la interfaz de supervisión con el `thread_id` informado.

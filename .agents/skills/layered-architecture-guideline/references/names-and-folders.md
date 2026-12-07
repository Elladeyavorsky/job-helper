# Nombres y carpetas

Se lee para inferir el mapa cuando falta, para el patrón de nombres y para nombrar operaciones. El mapa vive en `docs/ARCHITECTURE.md`. Las capas son roles, no nombres de carpeta. La estructura física es la del proyecto; se respeta (R-AGT-02, R-EST-04). Cada archivo se asigna a una sola capa.

## Inferir el mapa

Base de R-AGT-01. Si `docs/ARCHITECTURE.md` ya existe, se lee y no se completa: solo cambia la parte afectada cuando la tarea cambia una decisión estable (capas, módulos, framework, organización, variante de un módulo, errores, fronteras o una excepción). Conserva texto y rutas. No sustituyas el fichero ni reorganices carpetas para imitar ejemplos.

Si no existe `docs/ARCHITECTURE.md`:

1. Recorre el árbol e identifica qué rutas ya cumplen cada rol (controladores o pantallas, acceso a datos, reglas).
2. Identifica las rutas que impone el framework y las convenciones de nombres que ya se usan.
3. Para un rol sin ubicación, propone la más coherente con lo existente y evita niveles nuevos en la raíz. Si hace falta una carpeta nueva (por ejemplo, para shared o platform), usa el nombre habitual del stack (`core/`, `lib/`, `internal/`...); si no hay ninguno, el del rol (`shared/`, `platform/`). Anótala en el mapa.
4. Registra el mapa inferido en `docs/ARCHITECTURE.md` y, si el flujo es interactivo, confírmalo.
5. Solo si el proyecto está vacío y ni la petición, ni el mapa, ni el árbol, ni el framework fijan la organización, decide así:
   - **Un solo producto o dominio (por defecto): solo por capa.** Una carpeta por capa (`presentation/`, `application/`, `domain/`, `infrastructure/`) más `shared/` y `platform/`, bajo la raíz de código del stack (`src/`, `app/`...). Donde el framework mande otro nombre, se usa el suyo.
   - **Varios subdominios con poco en común: por módulo y capa.** `modules/<módulo>/{presentation,application,domain,infrastructure}` + `shared/` + `platform/`. También si la petición o el mapa lo piden.
   - Si no está claro y puedes preguntar, pregunta. Si no, solo por capa, anotada en el mapa; si hay duda real, `Por decidir` y va a «Huecos» con la recomendación «solo por capa».

Las desviaciones se escriben en «Excepciones y decisiones» de `docs/ARCHITECTURE.md`.

## Nombres

El patrón conceptual es fijo; la forma escrita (mayúsculas, separadores, sufijos, extensión) es la del proyecto. Si el proyecto ya usa otros sufijos para el mismo rol (`Handler`, `Service`), se mantienen.

| Artefacto | Capa | Patrón | Ejemplo |
| --- | --- | --- | --- |
| Controlador / *handler* | Presentación | Concepto + rol | `OrderController` |
| Operación de presentación | Presentación | Nombre del caso de uso que invoca | `addOrderLine` |
| Esquema de entrada | Presentación | Operación + `RequestSchema` | `AddLineRequestSchema` |
| Caso de uso | Aplicación | Verbo + objeto | `AddOrderLine` |
| Comando / consulta | Aplicación | Caso de uso + `Command` / `Query` | `AddOrderLineCommand` |
| DTO de salida | Aplicación | Sustantivo | `OrderSummary` |
| Puerto | Aplicación | Capacidad | `ProductCatalog`, `Clock` |
| Entidad / value object | Dominio | Sustantivo del negocio | `Order`, `Money` |
| Interfaz de repositorio | Dominio | Agregado + `Repository` | `OrderRepository` |
| Método de repositorio | Dominio | Pregunta u operación del negocio; `save` solo para el agregado | `findPendingOrdersOf`, `save` |
| Repositorio concreto | Infraestructura | Tecnología + interfaz | `SqlOrderRepository` |
| *Mapper* | Capa exterior de la frontera | `to` + destino, o origen + `Mapper` | `toOrderSummary` |
| Código de error | Dominio del módulo | `MÓDULO_MOTIVO` | `ORDER_NOT_FOUND` |

- **R-APL-01 (DEF)** Cada caso de uso DEBE representar una intención del usuario o del sistema y nombrarse con un verbo: `AddOrderLine`, `RegisterUser`, `CancelReservation`.
- **R-SHR-03 (DEF)** Shared NO DEBERÍA tener agrupaciones «cajón de sastre» (del tipo `utils` o `helpers`) sin un tema concreto. Cada agrupación tiene un propósito con nombre.
- **R-EST-03 (DEF)** Cada caso de uso DEBERÍA vivir en su propia unidad (archivo, clase o función) e identificarse con el nombre del caso de uso, escrito según la convención de nombres del proyecto.
- **R-EST-05 (DEF)** Los nombres de dominio y de casos de uso DEBEN usar el vocabulario del negocio. Los nombres técnicos (`Sql`, `Http`, `Redis`) DEBEN aparecer solo en infraestructura y en platform.

## Nombrar operaciones

Una operación se llama por lo que hace en el negocio, con el verbo que usaría alguien del negocio, tomado de las operaciones que ya existen en el código (R-EST-10).

| CRUD | Intención |
| --- | --- |
| `createOrder` | `placeOrder` |
| `patchOrder({ status })` | `confirmOrder`, `cancelOrder` |
| `deleteOrderLine` | `removeOrderLine` |
| `getOrder` | `findOrder` |

- **R-EST-09 (DEF)** Cada operación que define el proyecto (caso de uso, método de entidad, de repositorio o de puerto, operación de presentación y función de un cliente de API) DEBE nombrarse con un verbo del negocio y su objeto (`placeOrder`, `cancelOrder`). NO DEBE nombrarse con un verbo sin objeto de negocio (`update`, `handle`, `process`), con un verbo del protocolo (`post`, `patch`, `put`) ni con `get`, `fetch`, `update` o `delete` cuando el negocio tiene un término propio (`cancelOrder`, no `deleteOrder`). `create` y `delete` con su objeto valen solo si son literalmente la operación del negocio (`createCountry` en un catálogo de la variante ligera). Quedan fuera los nombres que impone el framework (R-EST-08), los accesores de datos que impone el lenguaje y lo privado de un adaptador.
- **R-EST-10 (DEF)** El proyecto DEBERÍA declarar en `docs/ARCHITECTURE.md` un único verbo de lectura (si no declara ninguno, `find`). El agente DEBE tomar el término de una operación de las que ya existen en el código del módulo; si el término es nuevo, lo fija en el plan de la tarea y, si el flujo es interactivo, lo confirma. Los términos de cada operación NO DEBEN añadirse a `docs/ARCHITECTURE.md`.
- **R-DOM-06 (DEF)** Los métodos de repositorio DEBEN nombrar la pregunta (`findPendingOrdersOf`) o la operación del negocio. En la variante completa, el repositorio de un agregado PUEDE persistirlo con `save`, porque la intención va en el método de la entidad; en la ligera, la función de acceso a datos se llama como la operación. NO DEBEN exponer actualizaciones genéricas (`update(id, cambios)`) ni filtros arbitrarios (`findBy(filtro)`).
- **R-INF-05 (DEF)** Un adaptador, incluido el cliente de API de un frontend, DEBE exponer solo los métodos del puerto o de la interfaz que implementa (`PaymentGateway.charge`). El método HTTP, la URL y las llamadas a la librería quedan dentro.
- **R-PRE-06 (DEF)** Una API HTTP DEBE tener una ruta por operación de negocio, con sustantivos del negocio y el método HTTP que corresponda (`POST /orders/{id}/lines`, `POST /orders/{id}/cancellation`). NO DEBE haber un `PATCH` ni un `PUT` genérico que haga operaciones distintas según los campos. El *handler* se llama como su caso de uso.

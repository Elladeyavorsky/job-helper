# Mapa de capas

Estas rutas son la única referencia válida para ubicar archivos. La plantilla se adapta al proyecto, nunca al revés.

Si el proyecto no tiene `docs/ARCHITECTURE.md`, copia este fichero y rellena cada `Por decidir`. Si ya lo tiene, no lo sustituyas ni cambies las rutas que ya hay.

Este fichero recoge decisiones estables y transversales del proyecto. Se escribe al crearlo y después solo cambia la parte afectada cuando una tarea cambia una de estas decisiones. Los detalles de cada tarea (nombres de operaciones, ficheros que toca, pasos de implementación) van en el plan de su issue.

## Mapa de capas

Si el proyecto tiene varias partes (por ejemplo backend y frontend), repite esta tabla y la sección "Verificación de fronteras" por cada parte, con la ruta de cada una y su propia herramienta.

| Rol | Ruta o glob | Notas |
| --- | --- | --- |
| Presentación | Por decidir | |
| Aplicación | Por decidir | |
| Dominio | Por decidir | |
| Infraestructura | Por decidir | |
| Shared | Por decidir | |
| Platform | Por decidir | |
| Raíz de composición | Por decidir | |
| Pruebas | Por decidir | |

## Módulos

Si el proyecto no tiene módulos (organización solo por capa), elimina esta sección completa, con su título.

- Cómo se reconoce un módulo: Por decidir
- API pública: Por decidir

## Framework

| Ruta impuesta | Rol | Restricción |
| --- | --- | --- |
| Por decidir | Por decidir | Por decidir |

## Intensidad y organización

Una línea por módulo (una sola, del proyecto, si no hay módulos), ligera o completa según «Intensidad y variante».
- Intensidad:
  - `<módulo>`: ligera | completa
- Organización: Por decidir (solo por capa si hay un solo dominio, que es lo habitual en un proyecto nuevo; por módulo y capa si hay varios subdominios con poco en común; la petición, el mapa, el árbol y el framework mandan antes)
- Nombres de archivo: Por decidir
- Unidades por archivo: Por decidir

## Estilo de los casos de uso

Por decidir (clases o funciones fábrica). El estilo es único en todos los módulos (R-PAR-08).

## Vocabulario de operaciones

Casos de uso, métodos, rutas y clientes de API se nombran con verbos del negocio, sin nombres genéricos de CRUD ni verbos del protocolo cuando el negocio tiene un término propio (R-EST-09). El término de cada operación se toma de las que ya existen en el código; uno nuevo se fija en el plan de su tarea, no aquí (R-EST-10).

- Verbo de lectura: Por decidir (si no se decide, `find`)

## Errores de dominio

- Cómo se entregan (excepciones o valores de error): Por decidir
- Dónde vive el catálogo: Por decidir
- `kind` además de VALIDATION, NOT_FOUND y CONFLICT: Por decidir
- Qué se hace fuera del dominio (protocolo, logs, trazabilidad): Por decidir

Una sola forma en todos los módulos (R-ERR-05). Si no hay nada decidido, la natural del lenguaje.

## Verificación de fronteras

- Herramienta: Por decidir
- Comando: Por decidir

**R-EST-06 (DEF)** El proyecto DEBERÍA verificar en integración continua las reglas R-GEN-04, R-DOM-01, R-PRE-04, R-SHR-01 y R-EST-02 con una herramienta automática de análisis de dependencias del ecosistema del proyecto, configurada con contratos de capas y de importaciones prohibidas sobre las rutas del mapa.

La herramienta la elige el proyecto según su stack. El agente anota aquí cómo se instala y qué comando la ejecuta.

## Excepciones y decisiones

Cualquier salto de un INV o desviación de un DEBERÍA se registra aquí.

| Fecha | Regla | Decisión | Motivo |
| --- | --- | --- | --- |
| | | | |

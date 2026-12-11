# Constitución de job-helper

## Objetivo

Ayudar a una persona que busca empleo a elegir dónde postularse y preparar sus propias candidaturas. La persona puede entender cada recomendación y revisar los borradores antes de usarlos.

## Alcance

- Comparar ofertas de un fichero local o de LinkedIn con el perfil y los criterios de quien busca empleo.
- Guardar el estado de la búsqueda, recuperar ofertas marcadas y preparar el CV y la carta para la oferta elegida.
- El alcance termina en la preparación de candidaturas para revisión humana. La selección de personal y el envío automático de candidaturas quedan fuera.

## Principios

- La puntuación y los motivos de cada oferta salen de reglas deterministas. La similitud entre ofertas se añade después del ranking.
- El CV conserva los hechos del original. La carta generada se entrega como borrador para revisión de la persona.
- La lectura de LinkedIn respeta los topes configurados y se detiene cuando detecta una señal de riesgo.
- Mantén las fronteras entre capas y comprueba los cambios de comportamiento con datos ficticios.
- Mantén los datos reales, las credenciales, las candidaturas generadas y la configuración local de agentes fuera de Git.

## Datos personales

- **Rol en el tratamiento:** Responsable del tratamiento, según la declaración de la persona responsable del proyecto del 2026-12-11.
- **Interesados:** La persona que busca empleo y, de forma incidental, personas identificables mencionadas en el texto de una oferta. El uso previsto es personal y no prevé tratar datos de menores.
- **Categorías especiales:** El uso previsto no contempla categorías especiales. La foto opcional del CV se usa para maquetar el PDF.
- **Estado de la DPIA:** Sin DPIA previa. Queda pendiente determinar si se exige una evaluación formal conforme al art. 35 del RGPD.

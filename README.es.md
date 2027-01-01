[English](README.md) · [Deutsch](README.de.md) · [Français](README.fr.md)

# eQ-3 MAX! Cube — Integración de Home Assistant

[![Sponsor on GitHub](https://img.shields.io/badge/%E2%9D%A4%20Sponsor%20on%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/Ebenhoeh80)
[![Donate via PayPal](https://img.shields.io/badge/%E2%9D%A4%20Donate-PayPal-00457C.svg?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.com/pool/9p84qTHCFr?sr=wccr)
[![Buy Me a Coffee](https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/daneben)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/default)

[![GitHub Release](https://img.shields.io/github/v/release/Ebenhoeh80/ha-maxcube)](https://github.com/Ebenhoeh80/ha-maxcube/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.3+-41BDF5.svg?logo=home-assistant&logoColor=white)](https://www.home-assistant.io)

Una integración moderna de Home Assistant, configurable desde la interfaz, para el
sistema de calefacción **eQ-3 / ELV MAX!**. Se comunica **en local** con la pasarela
LAN **MAX! Cube** original a través de TCP: el Cube permanece en su estado original
(sin flasheo, sin CUL/CUN, sin nube).

Es un sustituto con config flow de la integración `maxcube`, obsoleta y configurable
solo mediante YAML, que incluye Home Assistant Core.

> **Estado:** Integración pública mantenida por la comunidad para Home Assistant 2025.3+. Utiliza la pasarela LAN local del Cube y no tiene componente en la nube. Los dispositivos compatibles y los límites explícitos aparecen en [Dispositivos compatibles](#-dispositivos-compatibles).

> **Alcance:** Mantenga el puerto TCP `62910` y el puerto UDP de descubrimiento `23272` en una LAN doméstica o VLAN de confianza. La integración permite leer y realizar escrituras limitadas; no admite emparejar dispositivos, actualizar firmware ni varios ajustes de termostatos de pared.

---

## ✨ Características

- **Configuración desde la interfaz (config flow)**: el Cube se **detecta automáticamente**
  en su red (su dirección IP aparece rellenada); sin YAML.
- Entidades **Climate** para termostatos de radiador y de pared:
  - temperatura objetivo (pasos de 0,5 °C),
  - modos HVAC Auto / Calefacción / Apagado (Apagado = modo manual a 4,5 °C; Calefacción restaura el último punto de consigna real),
  - preajustes Boost, Confort, Eco, Ausente,
  - acción de calefacción derivada de la posición de la válvula,
  - puntos de consigna de confort/eco y posición de la válvula como atributos adicionales.
- **Programa de calefacción semanal** (lectura y escritura): el programa de cada termostato se muestra en el atributo `schedule`
  de la entidad climate (para cada día, los puntos de consigna con la hora hasta la que se aplica cada temperatura,
  con medios grados exactos), junto con `scheduled_temperature`, la temperatura que el programa fija en ese momento.
  El servicio `maxcube_local.get_schedule` lo devuelve como respuesta.
- **Sensores**: temperatura medida por termostato y apertura de la válvula (%) en cada termostato de radiador.
- **Sensores binarios**: contactos de ventana y puerta (abierto/cerrado cuando el Cube lo informa; si no, `unknown`)
  y avisos de batería baja por dispositivo.
- **Diagnóstico del Cube**: el **ciclo de trabajo** de radio (%) y el número de **ranuras de memoria libres**,
  leídos en cada sondeo. El Cube solo puede usar una parte limitada del tiempo de radio; al 100 % no envía
  comandos de radio durante aproximadamente una hora, así que vigile el ciclo de trabajo cuando cambie muchos ajustes.
- **Vuelve a encontrar el Cube tras un cambio de IP** (DHCP): el Cube se busca por su número de serie y la nueva
  dirección se guarda automáticamente.
- **Servicio `maxcube_local.reconnect`**: cierra la conexión con el Cube y vuelve a leer todos los datos.
- El **Cube** aparece como dispositivo central (hub) con su versión de firmware; todos los dispositivos
  se agrupan bajo él y se asignan a su habitación MAX!.
- **Opciones**: intervalo de sondeo ajustable (30–600 s).

---

## 🗓️ Programa de calefacción semanal

Cada termostato de radiador muestra su programa en el atributo `schedule` de la entidad climate y como respuesta
de `maxcube_local.get_schedule`. Para **cambiarlo**, use `maxcube_local.set_schedule` en uno o varios termostatos
de radiador (los termostatos de pared no se pueden programar aquí):

```yaml
action: maxcube_local.set_schedule
target:
  entity_id: climate.kinderzimmer_thermostat_kinderzimmer
data:
  days: [monday, tuesday, wednesday, thursday, friday]
  periods:
    - {until: "05:00", temperature: 17}
    - {until: "08:00", temperature: 21}
    - {until: "17:00", temperature: 18.5}
    - {until: "23:00", temperature: 21}
    - {until: "24:00", temperature: 17}
```

Cada periodo indica la temperatura que se aplica **hasta** la hora mostrada; el último periodo debe terminar a
`24:00`. Como máximo siete periodos por día, horas en pasos de 5 minutos y temperaturas en medios grados de 4,5
(«apagado») a 30,5 («encendido»). El mismo programa se escribe en cada día indicado; para otros periodos en otros
días, use `by_day` (ver más abajo). Añada `dry_run: true` para solo comprobar la solicitud: no se envía nada al Cube.

- Tras escribir, la integración lee el programa desde el Cube y comunica para cada día si el Cube muestra ahora
  exactamente lo que usted pidió: `confirmed`, o `sent_not_confirmed` cuando el Cube aceptó el mensaje pero sigue
  mostrando el programa antiguo. El Cube actualiza su copia solo después de que el termostato haya aceptado el cambio,
  lo que tarda unos dos minutos; mire por tanto el atributo `schedule` un poco más tarde. Si tras cinco minutos
  sigue apareciendo el programa antiguo, se registra un aviso en el log. Un día que el Cube rechaza genera un error.
- Cada día es un mensaje de radio. El servicio no escribe si el Cube ya ha usado el 90 % de su tiempo de radio
  (ver el sensor *Ciclo de trabajo de radio*).
- El programa solo tiene efecto mientras un termostato esté en modo **Auto**.
- El programa semanal se guarda por termostato. El software MAX! lo define por habitación; para mantener una
  habitación coherente, seleccione como destino todos los termostatos de radiador de esa habitación.

### Periodos distintos por día

`by_day` asigna a cada día sus propios periodos, en lugar de `days` y `periods` (no los use juntos):

```yaml
action: maxcube_local.set_schedule
target:
  entity_id: climate.kinderzimmer_thermostat_kinderzimmer
data:
  by_day:
    monday: [{until: "24:00", temperature: 17}]
    saturday: [{until: "08:00", temperature: 19}, {until: "24:00", temperature: 21}]
```

### Copiar un programa a otros termostatos

`maxcube_local.copy_schedule` copia el programa de un termostato de radiador (`source`) a otros termostatos de radiador
(`targets`), para los siete días o solo para los días indicados en `days`:

```yaml
action: maxcube_local.copy_schedule
data:
  source: climate.kinderzimmer_thermostat_kinderzimmer
  targets: [climate.schlafzimmer_thermostat, climate.gaestezimmer_thermostat]
  days: [saturday, sunday]   # opcional, por defecto: los siete días
```

Solo se escriben los días que difieren del programa de un destino. Antes del primer telegrama de radio, la integración
estima el tiempo de radio (unos 2,8 % por telegrama, sumado al ciclo de trabajo actual). Si el Cube llegara al 90 %,
la solicitud se rechaza y no se envía nada. La respuesta indica el resultado por termostato y día (`unchanged`,
`confirmed`, `sent_not_confirmed` o `failed`). El origen y los destinos deben ser termostatos de radiador del mismo Cube.

### Tarjeta del programa semanal

La integración incluye una tarjeta de Lovelace para ver y editar el programa: aparece en el selector de tarjetas como
**MAX! Cube weekly programme** (no hay que añadir ningún recurso a mano; tras una actualización, pulse `Ctrl+Shift+R`
para que el navegador cargue el nuevo archivo).

```yaml
type: custom:maxcube-schedule-card
entity: climate.kinderzimmer_thermostat_kinderzimmer   # opcional, si no, se muestra el primer termostato
size: medium                                           # small | medium | large
```

Arrastre las zonas para cambiar las horas, introduzca debajo la temperatura o la hora de fin, copie un día a otros días
y seleccione los termostatos en los que escribir. Solo se muestran los termostatos de radiador (los de pared no se pueden
programar). Sin ningún cambio no se envía nada, y solo se escriben los días modificados. **Cada día escrito en cada
termostato es un mensaje de radio y utiliza alrededor del 2,8 % del tiempo de radio del Cube**, por lo que la tarjeta
pide confirmación antes de escribir en más de un termostato o en más de tres días. Use la opción de simulación (dry-run)
para comprobar un programa sin enviarlo. La tarjeta fue aportada por @helpmeifyoucan.

---

## 🌡️ Pantalla del termostato de pared

La pantalla de un termostato de pared muestra la consigna (por defecto) o la temperatura ambiente medida.
Por cada termostato de pared, dos botones lo cambian: **Mostrar temperatura ambiente** y **Mostrar consigna**. Cada
pulsación envía un telegrama de radio. Si el Cube ya está al 90 % de su tiempo de radio, la pulsación se rechaza.
El Cube no puede informar del ajuste actual, así que la integración no muestra ningún estado para él. Los termostatos
de radiador no tienen este ajuste.

---

## 📦 Requisitos

- Una **pasarela LAN eQ-3 MAX! Cube** accesible en su red (puerto por defecto `62910`).
- Home Assistant **2025.3** o posterior.

---

## 🚀 Inicio rápido (HACS)

1. En HACS, busque **eQ-3 MAX! Cube** e instálelo.
2. Reinicie Home Assistant.
3. **Ajustes → Dispositivos y servicios → Añadir integración → eQ-3 MAX! Cube**, e introduzca la dirección IP
   del Cube (aparece rellenada cuando el Cube se encuentra automáticamente).

**Comprobación de éxito:** aparece la entrada de integración y se crean entidades climate o sensor para los dispositivos emparejados con el Cube.

Si todavía no la encuentra en HACS, añádala como repositorio personalizado: HACS → menú de tres puntos →
**Repositorios personalizados**, añada `https://github.com/Ebenhoeh80/ha-maxcube` con la categoría **Integration**
y, a continuación, instálela como se indica arriba.

(También puede copiar `custom_components/maxcube_local` en su carpeta `config/custom_components`.)

---

## 🔁 Migración desde la integración heredada

La integración `maxcube` incluida solo se configura mediante YAML y no tiene entrada de configuración, así que Home
Assistant no puede migrar nada automáticamente. Como ambas integraciones generan los ID de entidad a partir de los
**mismos nombres de dispositivo del Cube**, su historial, sus paneles y sus automatizaciones se conservan si hace un
cambio limpio:

1. Elimine el bloque `maxcube:` de `configuration.yaml` → **reinicie** Home Assistant.
2. Añada esta integración e introduzca la IP del Cube.

Las nuevas entidades recuperan los mismos ID `climate.<name>`, así que el historial del recorder continúa. Ajuste en
*Ajustes → Entidades* las que no coincidan exactamente.

---

## ⚠️ Notas importantes

- **Una sola conexión a la vez.** El Cube solo acepta un cliente. Cierre la aplicación MAX! del smartphone — y elimine
  la antigua integración YAML `maxcube:` — antes de añadir esta, o la configuración fallará con *No se puede conectar*.
- **Independiente de la integración core.** Elimine primero cualquier bloque `maxcube:` heredado de
  `configuration.yaml`; de lo contrario, la integración antigua seguirá ocupando la única conexión del Cube.
- La nube de MAX! fue desactivada por eQ-3 en 2023; esta integración nunca la ha utilizado.

---

## ⚙️ Configuración

| Ajuste | Dónde | Significado |
| :--- | :--- | :--- |
| Dirección IP | configuración, o **Reconfigurar** | Dirección del Cube. Aparece rellenada cuando el Cube responde a la difusión de búsqueda. |
| Puerto | configuración, o **Reconfigurar** | Por defecto `62910`. |
| Intervalo de sondeo | **Configurar** (opciones), 30–600 s | Cada cuánto se lee el Cube. Por defecto 60 s. Leer no consume apenas; el tiempo de radio se gasta sobre todo al escribir ajustes. |

**¿El Cube tiene una nueva dirección?** La integración lo busca por su número de serie y guarda la nueva dirección por sí
sola. Si eso no funciona, use **⋮ → Reconfigurar** en la entrada de la integración e introduzca la nueva IP; los
dispositivos, los nombres y el historial se conservan.

---

## 🖥️ Dispositivos compatibles

| Dispositivo | Compatible |
| :--- | :--- |
| Pasarela LAN MAX! Cube | sí (dispositivo central, firmware, ciclo de trabajo de radio, ranuras de memoria libres) |
| Termostato de radiador / thermostat+ | sí (climate, temperatura, posición de la válvula, batería, programa semanal en lectura y escritura) |
| Termostato de pared | sí (climate, temperatura, batería; el programa se muestra, no se escribe) |
| Contacto de ventana / puerta | sí (abierto/cerrado cuando se informa, batería) |
| Botón Eco | todavía no |

## 🔧 Funciones compatibles

Lectura: temperatura objetivo y medida, modo, preajustes, posición de la válvula, estado de la ventana (`unknown` cuando
el Cube no envía ningún bit de estado), batería, programa semanal, ciclo de trabajo de radio, ranuras de memoria libres.
Escritura: temperatura objetivo, modo HVAC, preajuste, programa semanal (termostatos de radiador). No compatible:
emparejar dispositivos, cambiar las temperaturas de confort/eco/ventana, modo vacaciones.

## 🔄 Actualización de datos

La integración sondea el Cube (en local, sin nube) cada 60 s por defecto. Cada sondeo abre una conexión breve y la
cierra de nuevo, para que otros clientes puedan usar el Cube entre medias. Los cambios que realiza en Home Assistant
se envían de inmediato y se vuelven a leer en el siguiente sondeo.

**Regla de funcionamiento:** espere al menos 60 segundos entre comandos dirigidos a habitaciones distintas.
Ahora los comandos de radio son observables: los sensores de diagnóstico y el informe de diagnóstico descargado
muestran el resultado `S:`, el ciclo de trabajo de radio, las ranuras libres y los telegramas pendientes en local.
El Cube no informa de la longitud de una cola. Consulte la [especificación del protocolo](docs/MAX-CUBE-PROTOCOL-SPECIFICATION.md)
para la referencia completa de mensajes, campos y niveles de confianza, y el [runbook](docs/RUNBOOK.md) para comparar los
códigos de habitación `C:` y `M:` y ver qué preguntas siguen abiertas.

## 💡 Casos de uso

- **Calentar antes la habitación de los niños los días lectivos:** llame a `maxcube_local.set_schedule` (ver arriba)
  desde una automatización o un script.
- **Avisar de una habitación fría:** una automatización sobre `climate.<habitación>` con una condición de plantilla que
  compare `current_temperature` con `temperature`.
- **Ahorrar calefacción al salir:** establezca el preajuste *Ausente* con `climate.set_preset_mode` cuando no quede nadie en casa.

## 🩺 Solución de problemas

| Problema | Qué comprobar |
| :--- | :--- |
| *No se puede conectar* durante la configuración | Cierre la aplicación MAX! y elimine cualquier bloque YAML `maxcube:` antiguo: el Cube solo admite un cliente. Compruebe la IP y el puerto. |
| Las entidades pasan a «no disponible» | El Cube es inaccesible. Mire el sensor **Conectividad**; asigne al Cube una dirección fija o confíe en la búsqueda automática. |
| Un termostato no muestra temperatura | Los termostatos de radiador solo informan de la temperatura medida en modo Auto/Manual, y únicamente después del primer contacto de radio. |
| Cambio de programa no visible | El Cube lo muestra tras unos dos minutos; vuelva a mirar el atributo `schedule`. |
| Escritura rechazada (ciclo de trabajo) | El Cube ha usado el 90 % de su tiempo de radio. Espere; al 100 % no envía nada durante aproximadamente una hora. |

### El Cube no envía la lista de dispositivos

Algunos Cubes envían su lista de habitaciones y dispositivos vacía, o solo como un fragmento `M:` incompleto. La integración
usa entonces la última lista guardada, que se conserva con la entrada y se elimina con ella. Los nombres de habitaciones y
dispositivos, así como los dispositivos emparejados desde entonces, se incorporan en cuanto el Cube vuelve a enviar una
lista completa y legible. Si persiste la indicación de reparación *MAX! Cube no envía la lista de dispositivos*, reinicie
el Cube (desconecte su alimentación durante 10 segundos) o revise el Cube en el software MAX!.

Mientras la lista de dispositivos se considere poco fiable, la integración **no** elimina automáticamente ningún dispositivo
de Home Assistant. Así se evita que un `M:` leído solo en parte borre termostatos que siguen emparejados. Si un dispositivo
ya no está realmente en el Cube, puede eliminarlo usted mismo: **Ajustes → Dispositivos y servicios → seleccione el
dispositivo → ⋮ → Eliminar**. La limpieza automática se reanuda tras tres sondeos `M:` completos consecutivos con la misma
lista de dispositivos; los dispositivos que el Cube ya no informe se eliminan entonces.

La causa del caso notificado en la discusión #53 sigue **sin establecerse**; la indicación de reparación permanece.

## 🗑️ Eliminación

**Ajustes → Dispositivos y servicios → eQ-3 MAX! Cube → ⋮ → Eliminar.** El Cube y sus dispositivos se eliminan de
Home Assistant; no se cambia nada en el propio Cube. Después, si lo desea, elimine la integración en HACS.

## Seguridad y privacidad

- El protocolo MAX! no ofrece autenticación; usa el Cube únicamente en una red doméstica o VLAN de confianza y limita el acceso a sus puertos TCP/UDP.
- Esta integración no usa cuentas cloud ni credenciales y se comunica solo con el Cube local.
- Los diagnósticos redactan identificadores y direcciones de red; revisa la salida antes de compartirla.
- Informa de vulnerabilidades de forma privada mediante [GitHub Security Advisories](https://github.com/Ebenhoeh80/ha-maxcube/security/advisories/new), no en una incidencia pública.

## ⚠️ Limitaciones conocidas

- El Cube solo acepta un cliente a la vez.
- Aquí no se pueden programar los termostatos de pared, y emparejar o eliminar dispositivos requiere el software MAX!.
- Home Assistant no guarda el programa de un termostato; se lee del Cube.
- Un dispositivo emparejado con el Cube aparece en el siguiente sondeo. Un dispositivo retirado del Cube desaparece de
  Home Assistant tras tres listas de dispositivos `M:` completas consecutivas con el mismo conjunto de dispositivos; mientras
  esa lista no sea fiable, permanece y puede eliminarse manualmente.

---

## 🙏 Créditos

Esta integración se basa en la biblioteca [`maxcube-api`](https://github.com/uebelack/python-maxcube-api).

Su plataforma climate **se deriva de la integración `maxcube` de Home Assistant Core**, que está bajo la licencia
Apache 2.0. La atribución requerida y una copia de esa licencia están en el archivo [`NOTICE`](NOTICE).

El proyecto comunitario [MassiPi/maxcube](https://github.com/MassiPi/maxcube) se consultó **solo como referencia**: no
tiene licencia y aquí no se incluye código de él.

---

## 🗺️ Hoja de ruta e ideas

Planificado y en estudio: **dé un 👍 a lo que le importe**, y aporte sus propias ideas:

- ✅ Programa semanal: ver (1.2.0) y definir (1.3.0) el programa de calefacción
- ✅ Avisos de reparación: Cube inaccesible durante seis horas, tiempo de radio casi agotado (1.5.0)
- 💡 Sensores de diagnóstico (consignas confort/eco/mín/máx)

➡️ Todas las ideas y votaciones: **[Discussions → Ideas](https://github.com/Ebenhoeh80/ha-maxcube/discussions/categories/ideas)**

---

## ❤️ Apoya este proyecto

<div align="center">

**Desarrollo y mantengo esta integración en mi tiempo libre y pago de mi bolsillo los gastos corrientes: mi tiempo, la electricidad, y las herramientas de desarrollo y el equipo informático que utilizo.**

Si le ahorra tiempo o problemas, una pequeña propina voluntaria ayuda a mantener el proyecto en marcha. Cada aportación, por pequeña que sea, se agradece muchísimo. ¡Gracias! 🙏

El patrocinio es voluntario y no da derecho a soporte, funciones ni tiempos de respuesta.

  <a href="https://github.com/sponsors/Ebenhoeh80">
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Sponsor%20on%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="GitHub Sponsors" height="42">
</a>
  <a href="https://www.paypal.com/pool/9p84qTHCFr?sr=wccr">
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Donate%20via%20PayPal-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Donate via PayPal" height="42">
</a>
  <a href="https://buymeacoffee.com/daneben">
  <img src="https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee" height="42">
</a>

</div>

---

## 📄 Licencia

MIT © 2026 Daniel Ebenhöh — véase [LICENSE](LICENSE).

Partes de la plataforma climate se derivan de la integración `maxcube` de Home Assistant Core, con licencia Apache-2.0;
véase [`NOTICE`](NOTICE) para la atribución y el texto de la licencia Apache 2.0.

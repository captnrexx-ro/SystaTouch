# SystaTouch para Home Assistant

[Deutsch](README.md) · [English](README.en.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Français](README.fr.md) · **Español**

SystaTouch lee los datos del regulador Paradigma Compact C a través de la red local. Incluye una pantalla virtual y un mapa de los menús. No requiere un servidor adicional ni una cuenta en la nube.

**Compatibilidad de la versión 0.10.1** · Las pruebas se realizaron con un Compact C 2.20 **con la pantalla en alemán**. La integración identifica las páginas por sus textos en alemán. Home Assistant puede estar en inglés. Si se detecta un SystaComfort II o un regulador desconocido, la configuración se detiene antes de acceder a la pantalla. La detección del SystaComfort II solo se ha probado mediante simulación. Puedes [comunicar tu modelo](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=regler.md) con los datos anónimos de la configuración.

## Funciones disponibles

- Consulta la presión de la caldera, las temperaturas de ida y retorno, las horas de funcionamiento y los arranques. Comprueba el circuito de calefacción, la temperatura exterior, el agua caliente sanitaria, la recirculación y el estado del sistema.
- Explora la pantalla virtual y consulta los tres programas de calefacción y los horarios de agua caliente y recirculación. De la tarjeta SD solo se muestra el estado.
- En modo instalador puedes leer once parámetros adicionales y solicitar un diagnóstico de la caldera. La demanda instantánea no permite calcular el tiempo real de funcionamiento del quemador. Cada lectura libera la pantalla y la siguiente requiere una nueva autenticación con el código guardado. El panel conserva la función de mando principal hasta que cierres el diagnóstico o transcurran 60 minutos de inactividad.

## En desarrollo

- **0.11.0 y 0.12.0 · En pruebas** — Detección de fallos de sondas y caldera, avisos opcionales, comprobación al cambiar el código de fallo Modbus y señal de control de la bomba en porcentaje. Comparación de ajustes antes y después del mantenimiento, tres informes imprimibles y exportación JSON/CSV. Los informes y las sugerencias para la Modula NT están en alemán.
- **0.13.0 · Prototipo** — Lectura de mediciones por UDP 7260 sin ocupar la pantalla.
- **0.14.0 y 0.15.0 · En estudio** — Comprobación de la coherencia de las mediciones, sincronización opcional del reloj y comparación de textos de la pantalla en varios idiomas.

## Uso con Modbus

Para lecturas frecuentes recomendamos [la integración Paradigma de nussfuellung](https://github.com/nussfuellung/paradigma-homeassistant). Modbus TCP deja libre la pantalla. En nuestras pruebas registró dos ciclos de carga del acumulador de 11 y 12 minutos y el funcionamiento posterior de la bomba entre dos lecturas completas de SystaTouch separadas por seis horas. Usa SystaTouch para la pantalla, los horarios y el seguimiento de la presión y la curva de calefacción. Elige una sola fuente por magnitud para las estadísticas a largo plazo.

## Instalación

1. Haz una copia de seguridad. Busca **SystaTouch** en HACS. Si no aparece, añade `https://github.com/captnrexx-ro/SystaTouch` como repositorio personalizado de tipo **Integration**. Para instalarlo manualmente, copia `custom_components/systatouch` del ZIP de la versión en `/config/custom_components/systatouch`.
2. Reinicia Home Assistant Core. En **Ajustes → Dispositivos y servicios → Añadir integración**, selecciona SystaTouch e introduce la dirección IPv4 local del regulador. Permite el tráfico UDP local por el puerto 8001 y el puerto S-Touch que indique el regulador.
3. Comprueba las primeras lecturas. Los valores restaurados conservan el atributo `systatouch_restored` hasta que se actualizan. Si la pantalla está ocupada, inténtalo más tarde. La pantalla virtual requiere permisos de administrador. Puedes importar [dashboard.yaml](dashboard.yaml) en un panel vacío y adaptar los identificadores de las entidades.

## Acceso y privacidad

La modificación de los parámetros de calefacción es experimental. Requiere acceso de instalador y una confirmación por cambio. Aparece un aviso si la versión no está verificada. Lee la [guía en alemán](ANLEITUNG.md) y comprueba cada ajuste en el regulador. El código se guarda en texto plano y puede incluirse en las copias de seguridad. Si tienes colectores solares, una caldera de pellets o menús diferentes, puedes [informar sobre una página](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=menue.md). Revisa los [datos de diagnóstico](DIAGNOSE.md). No publiques datos personales, códigos ni copias de seguridad.

Proyecto independiente de Paradigma. Parte de la comunicación con la pantalla se basa en [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1), © 2025 The beep-projects contributors. [GPL-3.0-or-later](LICENSE).

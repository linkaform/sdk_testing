"""Unitarios de do_checkout cuando quien cierra ya no está dentro de la caseta.

No están en test_unit_cases.py (tope de 10); se corren a mano:
    ./lkf test addons turnos/unit/test_cierre_turno.py -m unit
"""

import pytest
from .test_unit_cases import checkout_simulado
from ..data.turnos_data import (
    LOCATION,
    AREA,
    CHECKIN_ABIERTO,
    GUARDIA_ID,
)

# Usuario que no aparece en el turno: el guardia que ya cerró (doble clic en
# "Cerrar turno") o alguien que nunca entró a la caseta.
USUARIO_FUERA = GUARDIA_ID + 1


@pytest.mark.unit
def test_cerrar_cuando_ya_no_estas_dentro_no_cierra_la_caseta(accesos_no_api, mocker):
    """
    Si quien cierra ya no está dentro y siguen guardias, do_checkout se detiene
    con "Tu turno ya está cerrado" y no guarda nada ni cierra asistencias. Si
    sigue, cierra la caseta completa y saca a todos los que estaban dentro
    (josepato 133471-126, 02-dic: Jonathan cerró dos veces y sacó a 4).
    """
    acc = accesos_no_api
    guardar, asistencia = checkout_simulado(acc, mocker)
    mocker.patch.dict(acc.user, {"user_id": USUARIO_FUERA})

    with pytest.raises(Exception, match="Tu turno ya est"):
        acc.do_checkout(checkin_id=CHECKIN_ABIERTO["_id"], location=LOCATION, area=AREA)
    guardar.assert_not_called()
    asistencia.assert_not_called()


@pytest.mark.unit
def test_cierre_forzado_cierra_aunque_quien_cierra_no_este_dentro(accesos_no_api, mocker):
    """
    El cierre forzado sí cierra la caseta y la asistencia de los que siguen
    dentro aunque quien lo hace no esté en el turno. Si no, no hay forma de
    cerrar una caseta que se quedó abierta.
    """
    acc = accesos_no_api
    guardar, asistencia = checkout_simulado(acc, mocker)
    mocker.patch.dict(acc.user, {"user_id": USUARIO_FUERA})

    acc.do_checkout(checkin_id=CHECKIN_ABIERTO["_id"], location=LOCATION, area=AREA, forzar=True)

    guardar.assert_called_once()
    answers = guardar.call_args.kwargs["data"]["answers"]
    assert answers[acc.checkin_fields["checkin_type"]] == "cerrada"
    assert asistencia.call_args.args[0] == [GUARDIA_ID], f"Se cerró la asistencia de {asistencia.call_args.args[0]}"

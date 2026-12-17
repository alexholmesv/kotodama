"""DojoDesk translations: English msgid -> (Spanish, Catalan).

DojoDesk ships in English, Spanish and Catalan (Alex, 2026-12-16). Every string a DojoDesk
template marks with _() needs an entry here; `scripts/i18n/build_dojodesk_catalogs.py` writes
the .po/.mo files from it and lists anything missing (tests/test_dojodesk_i18n.py fails then).
Entries marked "old app" come from the original DojoDesk catalogs (github alexholmesv/dojodesk).
"""

# Strings the DojoDesk templates mark with _().
TEMPLATE_STRINGS = {
    # old app
    'Admin': ('Administrador', 'Administrador'),
    'Admin tools': ('Herramientas de administración', "Eines d'administració"),
    'Awarded by': ('Otorgado por', 'Atorgat per'),
    'Confirm password': ('Confirmar contraseña', 'Confirmar contrasenya'),
    'Current Grade': ('Grado actual', 'Grau actual'),
    'Dashboard': ('Panel principal', 'Tauler principal'),
    'Dojo Finances': ('Finanzas del dojo', 'Finances del dojo'),
    'Edit profile': ('Editar perfil', 'Editar perfil'),
    'Email': ('Correo electrónico', 'Correu electrònic'),
    'Events': ('Eventos', 'Esdeveniments'),
    'Finances': ('Finanzas', 'Finances'),
    'Hi': ('Hola', 'Hola'),
    'Log in': ('Iniciar sesión', 'Iniciar sessió'),
    'Log out': ('Cerrar sesión', 'Tancar sessió'),
    'Members': ('Miembros', 'Membres'),
    'My Profile': ('Mi perfil', 'El meu perfil'),
    'New event': ('Nuevo evento', 'Nou esdeveniment'),
    'New password': ('Nueva contraseña', 'Nova contrasenya'),
    'New post': ('Nueva publicación', 'Nova publicació'),
    'News': ('Noticias', 'Notícies'),
    'No events recorded yet.': ('Todavía no hay eventos registrados.', 'Encara no hi ha esdeveniments registrats.'),
    'No financial data this month yet.': ('Todavía no hay datos financieros este mes.',
                                          'Encara no hi ha dades financeres aquest mes.'),
    'No grade': ('Sin grado', 'Sense grau'),
    'No news yet.': ('Todavía no hay noticias.', 'Encara no hi ha notícies.'),
    'No upcoming events.': ('No hay próximos eventos.', 'No hi ha propers esdeveniments.'),
    'Owner': ('Propietario', 'Propietari'),
    'Password': ('Contraseña', 'Contrasenya'),
    'Past Events': ('Eventos pasados', 'Esdeveniments passats'),
    'Pending validation': ('Validación pendiente', 'Validació pendent'),
    'Student': ('Alumno', 'Alumne'),
    'Upcoming Events': ('Próximos eventos', 'Propers esdeveniments'),
    'Your password': ('Tu contraseña', 'La teva contrasenya'),
    'total': ('total', 'total'),
    # new in Kotodama
    'Add': ('Añadir', 'Afegir'),
    'Back to log in': ('Volver a iniciar sesión', 'Tornar a iniciar sessió'),
    'Choose a password of at least 8 characters.': ('Elige una contraseña de al menos 8 caracteres.',
                                                    'Tria una contrasenya de com a mínim 8 caràcters.'),
    'Could not change ND mode. Please try again.': ('No se ha podido cambiar el modo ND. Inténtalo de nuevo.',
                                                    "No s'ha pogut canviar el mode ND. Torna-ho a provar."),
    'Dojo': ('Dojo', 'Dojo'),
    'Enter your account email and we will send a reset link.': (
        'Escribe el correo de tu cuenta y te enviaremos un enlace para restablecer la contraseña.',
        "Escriu el correu del teu compte i t'enviarem un enllaç per restablir la contrasenya."),
    'Forgot password': ('He olvidado la contraseña', "He oblidat la contrasenya"),
    'Forgot your password?': ('¿Has olvidado la contraseña?', 'Has oblidat la contrasenya?'),
    'If an account exists for that email, a reset link is on its way. It expires in 30 minutes.': (
        'Si existe una cuenta con ese correo, te llegará un enlace para restablecer la contraseña. Caduca en 30 minutos.',
        "Si hi ha un compte amb aquest correu, t'arribarà un enllaç per restablir la contrasenya. Caduca en 30 minuts."),
    'Main navigation': ('Navegación principal', 'Navegació principal'),
    'Menu': ('Menú', 'Menú'),
    'ND mode': ('Modo ND', 'Mode ND'),
    'Navigation menu': ('Menú de navegación', 'Menú de navegació'),
    'Off': ('Desactivado', 'Desactivat'),
    'On': ('Activado', 'Activat'),
    'Open': ('Abrir', 'Obrir'),
    'Passport': ('Pasaporte', 'Passaport'),
    'Password updated. Please log in with your new password.': (
        'Contraseña actualizada. Inicia sesión con tu nueva contraseña.',
        'Contrasenya actualitzada. Inicia sessió amb la teva nova contrasenya.'),
    'Request a new link': ('Pedir un enlace nuevo', 'Demanar un enllaç nou'),
    'Send reset link': ('Enviar enlace', 'Enviar enllaç'),
    'Set password': ('Guardar contraseña', 'Desar contrasenya'),
    'Switch dojo': ('Cambiar de dojo', 'Canviar de dojo'),
    'This link is invalid or has expired.': ('Este enlace no es válido o ha caducado.',
                                             'Aquest enllaç no és vàlid o ha caducat.'),
}

# Messages the engine's sign-in and password-reset routes pass to DojoDesk templates as `error`
# (the templates show them through _(error)). Keep in step with vessel_engine/routes/auth.py and
# vessel_engine/password_policy.py.
ENGINE_MESSAGES = {
    'Access denied.': ('Acceso denegado.', 'Accés denegat.'),
    'No access to this vessel.': ('No tienes acceso a esta aplicación.', 'No tens accés a aquesta aplicació.'),
    'Invalid credentials.': ('Correo o contraseña incorrectos.', 'Correu o contrasenya incorrectes.'),
    'This reset link is invalid or has expired. Please request a new one.': (
        'Este enlace no es válido o ha caducado. Pide uno nuevo.',
        'Aquest enllaç no és vàlid o ha caducat. Demana-ne un de nou.'),
    'Passwords do not match.': ('Las contraseñas no coinciden.', 'Les contrasenyes no coincideixen.'),
}

# Engine messages DojoDesk rewords in its own karate voice, English included (Alex, 2026-12-17:
# "make it karate English and Spanish"). msgid -> (English, Spanish, Catalan). The engine's own
# wording (theatre jokes) stays for the theatre vessels; DojoDesk's English catalog replaces it.
DOJO_VOICE = {
    'Password must be at least 8 characters.': (
        'Password must be at least 8 characters. There are no shortcuts in the dojo.',
        'La contraseña debe tener al menos 8 caracteres. En el dojo no hay atajos.',
        'La contrasenya ha de tenir com a mínim 8 caràcters. Al dojo no hi ha dreceres.'),
    'Password must mix letters and numbers, like a good ensemble.': (
        'Password must mix letters and numbers, like kihon and kata.',
        'La contraseña debe combinar letras y números, como el kihon y el kata.',
        'La contrasenya ha de combinar lletres i números, com el kihon i el kata.'),
    'That is the house password, and everyone knows it. Pick one only you know.': (
        "That is the dojo's default password, and even the white belts know it. Pick one only you know.",
        'Esa es la contraseña por defecto del dojo y hasta los cinturones blancos la conocen. '
        'Elige una que solo sepas tú.',
        'Aquesta és la contrasenya per defecte del dojo i fins i tot els cinturons blancs la coneixen. '
        "Tria'n una que només sàpigues tu."),
}

LOCALES = ('es', 'ca')          # full catalogs; English needs only DOJO_VOICE

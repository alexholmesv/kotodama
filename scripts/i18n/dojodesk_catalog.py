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
    # My Profile, Edit profile, Change password (22.2.4; most from the old app)
    'About me': ('Sobre mí', 'Sobre mi'),
    'Address': ('Dirección', 'Adreça'),
    'Awarded': ('Otorgado', 'Atorgat'),
    'Back': ('Volver', 'Tornar'),
    'Cancel': ('Cancelar', 'Cancel·lar'),
    'Change Password': ('Cambiar contraseña', 'Canviar contrasenya'),
    'Change password': ('Cambiar contraseña', 'Canviar contrasenya'),
    'Click to choose a photo': ('Haz clic para elegir una foto', 'Fes clic per triar una foto'),
    'Click to replace photo': ('Haz clic para reemplazar la foto', 'Fes clic per reemplaçar la foto'),
    'Complete profile': ('Completar perfil', 'Completar perfil'),
    'Complete your profile': ('Completa tu perfil', 'Completa el teu perfil'),
    'Confirm new password': ('Confirmar nueva contraseña', 'Confirmar nova contrasenya'),
    'Contact': ('Contacto', 'Contacte'),
    'Current password': ('Contraseña actual', 'Contrasenya actual'),
    'Date of birth': ('Fecha de nacimiento', 'Data de naixement'),
    'Edit': ('Editar', 'Editar'),
    'Edit Profile': ('Editar perfil', 'Editar perfil'),
    'Emergency contact': ('Contacto de emergencia', "Contacte d'emergència"),
    'Emergency contact name': ('Nombre del contacto de emergencia', "Nom del contacte d'emergència"),
    'Emergency contact phone': ('Teléfono del contacto de emergencia', "Telèfon del contacte d'emergència"),
    'Emergency phone': ('Teléfono de emergencia', "Telèfon d'emergència"),
    'First name': ('Nombre', 'Nom'),
    'Full name': ('Nombre completo', 'Nom complet'),
    'Grade': ('Grado', 'Grau'),
    'Inactivity periods': ('Períodos de inactividad', "Períodes d'inactivitat"),
    'Last name': ('Apellidos', 'Cognoms'),          # the old app had "último" / "últim" (wrong)
    'Member since': ('Miembro desde', 'Membre des de'),
    'Name': ('Nombre', 'Nom'),
    'Personal information': ('Información personal', 'Informació personal'),
    'Phone': ('Teléfono', 'Telèfon'),
    'Phone number': ('Número de teléfono', 'Número de telèfon'),
    'Profile photo': ('Foto de perfil', 'Foto de perfil'),
    'Save profile': ('Guardar perfil', 'Desar perfil'),
    'Sensei': ('Sensei', 'Sensei'),
    'Street, City, Postcode': ('Calle, Ciudad, Código postal', 'Carrer, Ciutat, Codi postal'),
    'or drag and drop · JPG, PNG, GIF': ('o arrastra y suelta · JPG, PNG, GIF', 'o arrossega i deixa anar · JPG, PNG, GIF'),
    # Members list (22.2.2; filter words from the old app)
    '%(shown)s of %(total)s members': ('%(shown)s de %(total)s miembros', '%(shown)s de %(total)s membres'),
    'Active': ('Activo', 'Actiu'),
    'Active members': ('Miembros activos', 'Membres actius'),
    'All grades': ('Todos los grados', 'Tots els graus'),
    'All statuses': ('Todos los estados', 'Tots els estats'),
    'Clear filters': ('Quitar filtros', 'Treure filtres'),
    'Inactive': ('Inactivo', 'Inactiu'),
    'Inactive members': ('Miembros inactivos', 'Membres inactius'),
    'Mark %(name)s as active': ('Marcar a %(name)s como activo', 'Marcar %(name)s com a actiu'),
    'Mark %(name)s as inactive': ('Marcar a %(name)s como inactivo', 'Marcar %(name)s com a inactiu'),
    'No members match these filters.': ('Ningún miembro coincide con estos filtros.',
                                        'Cap membre coincideix amb aquests filtres.'),
    'No members yet.': ('Todavía no hay miembros.', 'Encara no hi ha membres.'),
    'Search': ('Buscar', 'Cercar'),
    'Search name, surname, email…': ('Buscar nombre, apellidos, correo…', 'Cercar nom, cognoms, correu…'),
    'Status': ('Estado', 'Estat'),
}

# Messages the engine passes to DojoDesk pages: sign-in / reset `error` values (shown through
# _(error)) and the messages the dojo profile pages translate with gettext(). Keep in step with
# the files listed in tests/test_dojodesk_i18n.py (ENGINE_SOURCES).
ENGINE_MESSAGES = {
    '%(name)s is now active.': ('%(name)s ahora está activo.', '%(name)s ara està actiu.'),
    '%(name)s is now inactive.': ('%(name)s ahora está inactivo.', '%(name)s ara està inactiu.'),
    'Access denied.': ('Acceso denegado.', 'Accés denegat.'),
    'No access to this vessel.': ('No tienes acceso a esta aplicación.', 'No tens accés a aquesta aplicació.'),
    'Invalid credentials.': ('Correo o contraseña incorrectos.', 'Correu o contrasenya incorrectes.'),
    'This reset link is invalid or has expired. Please request a new one.': (
        'Este enlace no es válido o ha caducado. Pide uno nuevo.',
        'Aquest enllaç no és vàlid o ha caducat. Demana-ne un de nou.'),
    'Passwords do not match.': ('Las contraseñas no coinciden.', 'Les contrasenyes no coincideixen.'),
    # vessel_engine/dojo_profile.py, db/member_profile.py, own_password.py (22.2.4)
    'Both current and new password are required.': ('Escribe la contraseña actual y la nueva.',
                                                     "Escriu la contrasenya actual i la nova."),
    'Current password is incorrect.': ('La contraseña actual no es correcta.', 'La contrasenya actual no és correcta.'),
    'Date of birth is not a valid date.': ('La fecha de nacimiento no es válida.', 'La data de naixement no és vàlida.'),
    'One of the fields is too long.': ('Uno de los campos es demasiado largo.', 'Un dels camps és massa llarg.'),
    'Password changed.': ('Contraseña cambiada.', 'Contrasenya canviada.'),
    'Photo upload is not available on this server yet.': ('Todavía no se pueden subir fotos en este servidor.',
                                                          'Encara no es poden pujar fotos en aquest servidor.'),
    'Please choose an image file (JPG, PNG or GIF).': ('Elige una imagen (JPG, PNG o GIF).', 'Tria una imatge (JPG, PNG o GIF).'),
    'Please enter your name.': ('Escribe tu nombre.', 'Escriu el teu nom.'),
    'Profile updated.': ('Perfil actualizado.', 'Perfil actualitzat.'),
    'That photo is too large (3 MB at most).': ('La foto es demasiado grande (3 MB como máximo).',
                                                'La foto és massa gran (3 MB com a màxim).'),
    'The photo could not be uploaded. Please try again.': ('No se ha podido subir la foto. Inténtalo de nuevo.',
                                                           "No s'ha pogut pujar la foto. Torna-ho a provar."),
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

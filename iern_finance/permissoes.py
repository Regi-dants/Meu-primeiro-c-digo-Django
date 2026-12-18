
GRUPO_TI = 'Administrador Geral (TI)'
GRUPO_DIRETOR = 'Diretor'
GRUPO_TESOUREIRA = 'Tesoureira'


def eh_ti(usuario):
    return (
        usuario.is_authenticated
        and usuario.groups.filter(name=GRUPO_TI).exists()
    )


def eh_diretor(usuario):
    return (
        usuario.is_authenticated
        and usuario.groups.filter(name=GRUPO_DIRETOR).exists()
    )


def eh_tesoureira(usuario):
    return (
        usuario.is_authenticated
        and usuario.groups.filter(name=GRUPO_TESOUREIRA).exists()
    )


def pode_gerenciar_usuarios(usuario):
    return (
        usuario.is_authenticated
        and usuario.is_active
        and (eh_ti(usuario) or eh_diretor(usuario))
    )


def pode_gerenciar_usuario(usuario_logado, usuario_alvo):
    if not pode_gerenciar_usuarios(usuario_logado):
        return False

    # O Diretor não pode alterar a própria conta.
    

    # Somente o TI pode gerenciar contas do próprio grupo.
    if eh_ti(usuario_alvo) and not eh_ti(usuario_logado):
        return False

    return True


def pode_atribuir_perfil(usuario, nome_grupo):
    if not pode_gerenciar_usuarios(usuario):
        return False

    if nome_grupo not in (
        GRUPO_TI,
        GRUPO_DIRETOR,
        GRUPO_TESOUREIRA,
    ):
        return False

    # O Diretor não pode conceder o perfil de TI.
    if nome_grupo == GRUPO_TI and not eh_ti(usuario):
        return False

    return True

from .permissoes import pode_gerenciar_usuarios


def permissoes_usuario(request):
    return {
        'pode_gerenciar_usuarios': pode_gerenciar_usuarios(request.user)
    }
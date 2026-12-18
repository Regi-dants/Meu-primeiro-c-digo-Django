import re


def formatar_cnpj(cnpj):
    if not cnpj:
        return ""

    cnpj = re.sub(r'[^A-Za-z0-9]', '', str(cnpj)).upper()

    if len(cnpj) != 14:
        return cnpj

    return f'{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}'


def formatar_cpf(cpf):
    if not cpf:
        return ""

    cpf = re.sub(r'\D', '', str(cpf))

    if len(cpf) != 11:
        return cpf

    return f'{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}'


def formatar_telefone(numero):
    if not numero:
        return ""

    numero = re.sub(r'\D', '', str(numero))

    if len(numero) == 11:
        return f'({numero[:2]}) {numero[2:7]}-{numero[7:]}'

    if len(numero) == 10:
        return f'({numero[:2]}) {numero[2:6]}-{numero[6:]}'

    return numero
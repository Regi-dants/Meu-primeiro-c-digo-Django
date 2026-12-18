from django.apps import AppConfig


class IernFinanceConfig(AppConfig):
    name = 'iern_finance'

    def ready(self):
        import iern_finance.signals

# MySQL Tuner (sugestões de configuração)

Utilitário em Python 3 para Windows e Linux que detecta informações básicas do host e gera arquivos de exemplo para MySQL 5.5.36, 5.7.44 e 8.0+.

## Uso

```powershell
python .\mysql_tuner.py
python .\mysql_tuner.py --output-dir .\saida --workload oltp
python .\mysql_tuner.py --datadir "D:\Dados MySQL" --workload analytics
```

```bash
python3 ./mysql_tuner.py
python3 ./mysql_tuner.py --output-dir ./saida --workload oltp
python3 ./mysql_tuner.py --datadir /var/lib/mysql --workload analytics
```

O diretório `mysql-tuner-output` conterá `my-5.5.36.ini`, `my-5.7.44.ini`, `my-8.0-plus.ini` e `relatorio.json`. O programa não altera nem instala a configuração ativa do MySQL. Opções:

- `--workload`: `oltp`, `mixed` (padrão) ou `analytics`.
- `--output-dir`: diretório de saída.
- `--datadir`: caminho usado para verificar o espaço livre e incluído nos arquivos sugeridos.

## O que é analisado

Sistema operacional e arquitetura, quantidade de CPUs lógicas, RAM total, espaço livre no caminho avaliado e saída de `mysql --version`, se o executável estiver no `PATH`. As recomendações calculam limites iniciais a partir de RAM, CPUs e perfil selecionado. Não medem uso real, carga, latência, conexões, armazenamento, binlogs nem configuração atual.

## Aplicação e compatibilidade

Revise o arquivo gerado para o sistema e a distribuição instalados antes de copiá-lo para o local de configuração do MySQL. As localizações variam entre Windows e distribuições Linux. Faça backup do arquivo atual e valide a configuração em ambiente de teste antes de reiniciar o serviço. MySQL 5.5 e 5.7 são versões antigas; confirme a documentação e as opções aceitas pela versão exata do servidor. O arquivo de MySQL 8.0 omite as opções de query cache removidas nessa série.

Somente Python 3 e biblioteca padrão são necessários.

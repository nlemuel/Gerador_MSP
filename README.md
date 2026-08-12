# Gerador MSP

Aplicativo desktop Windows para gerar uma única planilha MSP com ofertas de várias escolas.

## Uso

1. Abra `Gerador MSP Atualizado.exe`.
2. Selecione a planilha `.xlsx` usada como modelo.
3. Preencha uma escola e escolha o Metadata que será enviado nas ofertas dessa unidade.
4. Selecione as opções de **Etapa — Turma**. Em **Turnos por etapa**, marque os turnos oferecidos por Infantil, Fund. I, Fund. II e Médio de forma independente.
   - Marque o cabeçalho de um turno para aplicá-lo a todas as etapas ativas.
   - Use **Manhã + Tarde para todas** como configuração inicial rápida e ajuste somente as exceções.
   - Use **Aplicar às demais** ao lado de uma etapa ou **Copiar 1ª etapa** quando várias etapas tiverem a mesma grade de turnos.
   - A quantidade de ofertas é recalculada imediatamente para cada etapa e para o total.
5. Clique em **Configurar valores por oferta**. Cada combinação terá sua própria mensalidade, desconto, matrícula e vagas.
   - Use a roda do mouse sobre qualquer parte da tabela para subir ou descer as ofertas.
   - Use **Tab** para avançar pelos campos, linha a linha.
   - Use **Ctrl+Z** para desfazer a última edição de célula ou a última aplicação em lote.
   - Use **Ctrl+D** ou **Aplicar 1ª linha por etapa/turno** para preencher para baixo os valores da primeira turma apenas dentro do mesmo grupo (por exemplo, Infantil/Manhã).
   - Use **Ctrl+A** ou **Aplicar 1ª linha a todas** quando todas as ofertas tiverem os mesmos valores.
   - Após **Ctrl+D**, o cursor avança para a primeira célula vazia; após **Ctrl+A**, vai para a última célula.
   - Use **Ctrl+S** ou **Salvar ofertas** para validar e confirmar todas as ofertas.
6. Clique em **+ Adicionar Escola**.
7. Repita para todas as unidades.
8. Remova qualquer escola incorreta antes de gerar.
9. Clique em **Gerar Planilha** e confirme o resumo.

O arquivo é salvo automaticamente em `Área de Trabalho\MSPoutput`. O modelo selecionado nunca é modificado.

## Regras do modelo

- Deve existir a aba `Modelo Sem Parar` com as colunas esperadas até `Metadata`.
- Deve haver pelo menos um Metadata válido no formato `email:nome@dominio`; o aplicativo permite selecionar qualquer Metadata listado no modelo.
- As listas da interface são lidas das abas `Padrao` e `Parcerias`.
- As opções de 1º, 2º e 3º ano aparecem separadamente para Ensino Fundamental I e Ensino Médio, evitando ambiguidade.

## Desenvolvimento

Requer Python 3.11+ e `openpyxl`.

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
$env:PYTHONPATH = "src"
python -m gerador_msp
```

Estrutura principal:

```text
src/gerador_msp/  Código da interface e geração da planilha
assets/           Ícone original em PNG e ícone multirresolução do Windows
scripts/          Automação do build
tests/            Testes automatizados
outputs/          Executáveis locais, ignorados pelo Git
```

Para gerar o executável Windows com o ícone incorporado:

```powershell
.\scripts\build.ps1
```

## Publicação

O código-fonte deve permanecer no repositório. Para o usuário final, crie uma Release baseada em uma tag como `v1.0.0` e anexe o arquivo `outputs\Gerador MSP Atualizado.exe`.

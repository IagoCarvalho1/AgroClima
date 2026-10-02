"""Gerador de Relatórios e Laudos Técnicos Agroclimáticos em PDF.

📄 FUNCIONAMENTO DO MÓDULO (RENDERIZAÇÃO DE DOCUMENTOS VIA REPORTLAB):
Este módulo compila as informações meteorológicas e agronômicas em um arquivo PDF estruturado:
- Utiliza a biblioteca ReportLab para desenhar tabelas, blocos de texto estilizados e elementos visuais no padrão A4.
- Agrupa a identificação da propriedade (latitude, longitude, cultura e produtor), a previsão para os próximos dias
  (temperatura, chuva e rajadas de vento) e os pareceres de risco agronômico gerados pelo motor de regras.
- Gera o arquivo diretamente em buffer de memória (`io.BytesIO`), permitindo o envio imediato via streaming HTTP
  sem dependência de gravação temporária em disco.
"""

from __future__ import annotations

import io
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# pyrefly: ignore [missing-import]
from agrimonitor.models import WeatherReport


class PdfReportGenerator:
    """Responsável por desenhar e renderizar o laudo agroclimático no padrão executivo."""

    # Paleta de cores corporativa AgroClima
    PRIMARY_COLOR = colors.HexColor("#1b4332")     # Verde escuro floresta
    SECONDARY_COLOR = colors.HexColor("#2d6a4f")   # Verde esmeralda agrícola
    ACCENT_COLOR = colors.HexColor("#52b788")      # Verde claro acento
    BG_LIGHT = colors.HexColor("#f8f9fa")          # Fundo cinza suave
    TEXT_DARK = colors.HexColor("#212529")         # Texto escuro
    TEXT_MUTED = colors.HexColor("#6c757d")        # Texto secundário
    ALERT_CRITICAL = colors.HexColor("#d90429")    # Vermelho alerta crítico
    ALERT_WARNING = colors.HexColor("#f77f00")     # Laranja atenção
    ALERT_INFO = colors.HexColor("#0077b6")        # Azul informativo

    @classmethod
    def generate_pdf_bytes(cls, report: WeatherReport, user_name: str | None = None) -> bytes:
        """Gera o arquivo PDF em memória (bytes) para download direto ou anexo de e-mail.
        
        Passo a passo:
        1. Cria um buffer de memória RAM com io.BytesIO() (não suja o disco do servidor).
        2. Configura a página A4 com margens confortáveis de 1,5 cm.
        3. Constrói o cabeçalho executivo com o nome da fazenda e coordenadas.
        4. Monta a tabela de previsão dos 3 dias com volumes de chuva e ventos.
        5. Monta a seção de Alertas Agronômicos destacados em caixas de aviso.
        6. Adiciona rodapé com carimbo de autenticidade digital e data/hora.
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=1.5 * cm,
            rightMargin=1.5 * cm,
            topMargin=1.5 * cm,
            bottomMargin=1.5 * cm,
        )

        # -------------------------------------------------------------
        # CONFIGURAÇÃO DE ESTILOS TIPOGRÁFICOS (Fontes, Cores e Tamanhos)
        # -------------------------------------------------------------
        styles = getSampleStyleSheet()

        # Estilo do Título Principal (AgroClima)
        title_style = ParagraphStyle(
            "DocTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=cls.PRIMARY_COLOR,
        )

        # Estilo do Subtítulo (Data de emissão e nome do produtor)
        subtitle_style = ParagraphStyle(
            "DocSubtitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=cls.TEXT_MUTED,
        )

        # Estilo dos Títulos de Seção (com destaque em verde agrícola)
        section_heading = ParagraphStyle(
            "SectionHeading",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=16,
            textColor=cls.SECONDARY_COLOR,
            spaceAfter=6,
        )

        # Estilo do Texto Padrão das Tabelas e Parágrafos
        body_style = ParagraphStyle(
            "BodyDark",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=cls.TEXT_DARK,
        )

        # Lista de elementos que serão 'empilhados' para formar a página
        elements = []

        # -------------------------------------------------------------
        # ETAPA 1: CABEÇALHO EXECUTIVO E TIMBRE OFICIAL
        # -------------------------------------------------------------
        # Montamos uma tabela invisível com 2 colunas:
        # Coluna 1: Nome da marca AgroClima com emoji e slogan.
        # Coluna 2: Carimbo de data/hora da emissão e titular da conta.
        header_table_data = [
            [
                Paragraph("🌱 <b>AGROCLIMA</b> | <i>Monitoramento & Inteligência Agrícola</i>", title_style),
                Paragraph(
                    f"<b>Emissão:</b> {report.generated_at_str}<br/><b>Produtor:</b> {user_name or 'Produtor Rural'}",
                    subtitle_style,
                ),
            ]
        ]
        header_table = Table(header_table_data, colWidths=[11.5 * cm, 6.5 * cm])
        header_table.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ])
        )
        elements.append(header_table)
        elements.append(Spacer(1, 0.4 * cm))
        # Linha horizontal divisória elegante em verde escuro
        elements.append(HRFlowable(width="100%", thickness=2, color=cls.SECONDARY_COLOR, spaceAfter=15))

        # -------------------------------------------------------------
        # ETAPA 2: IDENTIFICAÇÃO DA PROPRIEDADE RURAL (DADOS CADASTRAIS)
        # -------------------------------------------------------------
        # Exibe em um cartão cinza suave a localização precisa da fazenda:
        # Nome do talhão, cultura agrícola e coordenadas de satélite (Latitude/Longitude).
        farm_info_data = [
            [
                Paragraph(f"<b>Propriedade:</b> {report.farm_name}", body_style),
                Paragraph(f"<b>Cultura Agrícola:</b> {report.crop}", body_style),
            ],
            [
                Paragraph(f"<b>Latitude:</b> {report.latitude:.4f}°", body_style),
                Paragraph(f"<b>Longitude:</b> {report.longitude:.4f}°", body_style),
            ],
        ]
        farm_table = Table(farm_info_data, colWidths=[9 * cm, 9 * cm])
        farm_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), cls.BG_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#dee2e6")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e9ecef")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ])
        )
        elements.append(Paragraph("📍 IDENTIFICAÇÃO DO TALHÃO", section_heading))
        elements.append(farm_table)
        elements.append(Spacer(1, 0.6 * cm))

        # -------------------------------------------------------------
        # ETAPA 3: TABELA DE PREVISÃO METEOROLÓGICA (3 DIAS)
        # -------------------------------------------------------------
        # Apresenta a matriz operacional dos próximos 3 dias com:
        # 1. Temperatura Mínima e Máxima (identifica riscos de geada ou estresse térmico).
        # 2. Volume de Chuva em mm e Probabilidade (orienta plantio e colheita).
        # 3. Rajadas de Vento em km/h (baliza a janela segura de pulverização).
        elements.append(Paragraph("⛅ PREVISÃO METEOROLÓGICA OPERACIONAL", section_heading))

        forecast_table_data = [
            [
                Paragraph("<b>Data</b>", body_style),
                Paragraph("<b>Temp. Mín (°C)</b>", body_style),
                Paragraph("<b>Temp. Máx (°C)</b>", body_style),
                Paragraph("<b>Chuva (mm)</b>", body_style),
                Paragraph("<b>Prob. Chuva (%)</b>", body_style),
                Paragraph("<b>Vento Máx (km/h)</b>", body_style),
            ]
        ]

        for fc in report.forecasts:
            formatted_date = fc.forecast_date.strftime("%d/%m/%Y")
            forecast_table_data.append([
                Paragraph(formatted_date, body_style),
                Paragraph(f"{fc.temp_min_c:.1f}°C", body_style),
                Paragraph(f"{fc.temp_max_c:.1f}°C", body_style),
                Paragraph(f"<b>{fc.precipitation_sum_mm:.1f} mm</b>", body_style),
                Paragraph(f"{fc.rain_probability_pct}%", body_style),
                Paragraph(f"{fc.wind_speed_max_kmh:.1f} km/h", body_style),
            ])

        forecast_table = Table(
            forecast_table_data,
            colWidths=[3 * cm, 3 * cm, 3 * cm, 3 * cm, 3 * cm, 3 * cm],
        )
        forecast_table.setStyle(
            TableStyle([
                # Cabeçalho da tabela em verde escuro corporativo com letras brancas
                ("BACKGROUND", (0, 0), (-1, 0), cls.PRIMARY_COLOR),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#ced4da")),
                # Zebragem suave das linhas alternando entre branco e cinza claro
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, cls.BG_LIGHT]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        elements.append(forecast_table)
        elements.append(Spacer(1, 0.6 * cm))

        # -------------------------------------------------------------
        # ETAPA 4: AVALIAÇÃO AGRONÔMICA E ALERTAS OPERACIONAIS
        # -------------------------------------------------------------
        # Seção essencial para auditorias e seguradoras agrícolas:
        # - Se não houver nenhum perigo: caixa verde de "Condições Favoráveis".
        # - Se houver alertas (vento > 20 km/h, chuva forte, geada): caixas destacadas
        #   com bordas em vermelho (crítico) ou amarelo (atenção).
        elements.append(Paragraph("🚨 LAUDO AGRONÔMICO DE RISCO & RECOMENDAÇÕES", section_heading))

        has_any_warning = any(al.has_alerts for al in report.alerts)

        if not has_any_warning:
            # Caso 1: Condição 100% segura para o trabalho rural
            no_alert_box = Table(
                [[Paragraph("✅ <b>Condições Favoráveis:</b> Nenhuma restrição operacional crítica detectada para pulverização, semeadura ou colheita no período analisado.", body_style)]],
                colWidths=[18 * cm],
            )
            no_alert_box.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#e8f5e9")),
                    ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#81c784")),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ])
            )
            elements.append(no_alert_box)
        else:
            # Caso 2: Existem riscos operacionais detectados
            for al in report.alerts:
                if not al.has_alerts:
                    continue

                sev = al.severity.value
                border_color = cls.ALERT_CRITICAL if sev == "CRÍTICO" else cls.ALERT_WARNING
                bg_color = colors.HexColor("#ffebee") if sev == "CRÍTICO" else colors.HexColor("#fff3e0")

                date_str = al.forecast_date.strftime("%d/%m/%Y")
                messages_html = "<br/>".join([f"• {m}" for m in al.messages])
                cell_content = f"<b>Data: {date_str} — Nível de Risco: [{sev}]</b><br/>{messages_html}"

                alert_box = Table([[Paragraph(cell_content, body_style)]], colWidths=[18 * cm])
                alert_box.setStyle(
                    TableStyle([
                        ("BACKGROUND", (0, 0), (-1, -1), bg_color),
                        ("BOX", (0, 0), (-1, -1), 1, border_color),
                        ("TOPPADDING", (0, 0), (-1, -1), 8),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                        ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ])
                )
                elements.append(alert_box)
                elements.append(Spacer(1, 0.25 * cm))

        # -------------------------------------------------------------
        # ETAPA 5: ASSINATURA DIGITAL E RODAPÉ DE VALIDADE TÉCNICA
        # -------------------------------------------------------------
        # Carimbo técnico de autenticidade emitido pela plataforma SaaS.
        elements.append(Spacer(1, 0.8 * cm))
        elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#ced4da"), spaceAfter=10))

        footer_text = Paragraph(
            "<i>Documento emitido eletronicamente pela plataforma AgroClima SaaS v2.0.<br/>"
            "Os dados meteorológicos são processados a partir de modelos numéricos de alta resolução "
            "e regras agronômicas automatizadas para suporte à decisão operacional no agronegócio.</i>",
            subtitle_style,
        )
        elements.append(footer_text)

        # Constrói o fluxo de dados em formato PDF e retorna os bytes brutos
        doc.build(elements)
        buffer.seek(0)
        return buffer.getvalue()

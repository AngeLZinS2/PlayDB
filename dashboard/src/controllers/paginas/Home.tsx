/**
 * A Home: a vitrine animada e interativa do PlayDB antes de entrar no painel.
 *
 * Mantem o mesmo sistema visual do instrumento (grafite morno #0f1114, cobalto
 * #5a8cff, esmeralda #40d19e e ambar #f3b13b), conectado aos endpoints reais
 * (`useVisaoGeral`, `useMaisJogadosSteam`, `useDestaquesHome`) sem mock.
 */

import { useMemo, useState, type MouseEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useDestaquesHome, useMaisJogadosSteam, useVisaoGeral } from "@models/api/consultas";
import type { ConfrontoAoVivo, DestaqueConfronto, MaisJogadoSteam } from "@models/api/tipos";
import { useContagem, useVisivel } from "@models/hooks/animacao";
import { useParalaxeMouse } from "@models/hooks/paralaxe";
import { Icone } from "@views/componentes/base";
import { CapaJogo } from "@views/componentes/CapaJogo";
import { FundoParticulas } from "@views/componentes/FundoParticulas";
import { SeletorIdioma } from "@views/componentes/SeletorIdioma";
import { corDoJogo } from "@views/tema";
import { fmtCurto, fmtNumero, fmtQuando } from "@util/formatos";

function aoTiltarCartao(evento: MouseEvent<HTMLElement>) {
  const alvo = evento.currentTarget;
  const retangulo = alvo.getBoundingClientRect();
  const px = (evento.clientX - retangulo.left) / retangulo.width - 0.5;
  const py = (evento.clientY - retangulo.top) / retangulo.height - 0.5;
  alvo.style.transform =
    `perspective(900px) rotateX(${(-py * 7).toFixed(2)}deg) ` +
    `rotateY(${(px * 7).toFixed(2)}deg) translateZ(0)`;
}

function aoDestiltarCartao(evento: MouseEvent<HTMLElement>) {
  evento.currentTarget.style.transform = "";
}

interface Pilar {
  codigo: string;
  selo: string;
  icone: string;
  chave: "catalogo" | "esports" | "modelos" | "assistente";
  destino: string;
  cor: "primary" | "secondary" | "tertiary";
}

const PILARES: Pilar[] = [
  { codigo: "01", selo: "STEAM & XBOX", icone: "sports_esports", chave: "catalogo", destino: "/catalogo/steam", cor: "primary" },
  { codigo: "02", selo: "LIVE", icone: "emoji_events", chave: "esports", destino: "/esports", cor: "tertiary" },
  { codigo: "03", selo: "ML", icone: "model_training", chave: "modelos", destino: "/recomendacoes", cor: "secondary" },
  { codigo: "04", selo: "LLM", icone: "smart_toy", chave: "assistente", destino: "/assistente", cor: "primary" },
];

const CORES_PILAR: Record<Pilar["cor"], { texto: string; caixa: string; anel: string; glow: string }> = {
  primary: {
    texto: "text-primary",
    caixa: "bg-primary-container/15 border-primary-container/30 text-primary",
    anel: "hover:border-primary-container/60 hover:shadow-[0_18px_45px_-20px_rgba(90,140,255,0.45)]",
    glow: "bg-primary-container/20",
  },
  secondary: {
    texto: "text-secondary",
    caixa: "bg-secondary-container/25 border-secondary/30 text-secondary",
    anel: "hover:border-secondary/60 hover:shadow-[0_18px_45px_-20px_rgba(243,177,59,0.4)]",
    glow: "bg-secondary-fixed-dim/20",
  },
  tertiary: {
    texto: "text-tertiary",
    caixa: "bg-tertiary-container/15 border-tertiary-container/30 text-tertiary",
    anel: "hover:border-tertiary-container/60 hover:shadow-[0_18px_45px_-20px_rgba(64,209,158,0.45)]",
    glow: "bg-tertiary-container/20",
  },
};

const ANGULOS_PAREDE = [-4, 3, -2, 4, -3, 3.5, -3.5, 2, -2.5, 3];

function CartaoEstatistica({
  icone,
  valor,
  rotulo,
  barraClasse,
  corTexto,
}: {
  icone: string;
  valor: number | null;
  rotulo: string;
  barraClasse: string;
  corTexto: string;
}) {
  return (
    <div className="group relative overflow-hidden rounded-xl border border-outline-variant/25 bg-surface-container-low/85 p-space-base backdrop-blur-md transition-all duration-300 hover:-translate-y-0.5 hover:border-outline-variant/60 hover:bg-surface-container sm:p-space-lg 2xl:p-space-xl">
      <div className={`absolute inset-x-0 top-0 h-[2px] ${barraClasse} opacity-75 transition-opacity group-hover:opacity-100`} aria-hidden />
      <div className="flex items-center justify-between gap-space-xs">
        <span className="font-label-caps text-label-caps uppercase tracking-widest text-outline 2xl:text-[12px]">
          {rotulo}
        </span>
        <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-surface-container-highest/80 2xl:h-10 2xl:w-10 ${corTexto}`}>
          <Icone nome={icone} className="text-[18px]" />
        </span>
      </div>
      <div className={`mt-space-sm whitespace-nowrap font-title-code text-[clamp(1rem,0.72rem+1.3vw,1.875rem)] font-semibold tabular-nums 2xl:text-[2.25rem] min-[2200px]:text-[2.6rem] ${corTexto}`}>
        {valor === null ? "—" : fmtNumero(Math.round(valor))}
      </div>
    </div>
  );
}

function EscudoEquipe({ logo, nome, tag }: { logo: string | null; nome: string; tag: string | null }) {
  const [falhou, setFalhou] = useState(false);
  const sigla = (tag || nome.slice(0, 2)).toUpperCase();

  if (logo && !falhou) {
    return (
      <img
        src={logo}
        alt={nome}
        loading="lazy"
        onError={() => setFalhou(true)}
        className="h-7 w-7 shrink-0 rounded-md bg-surface-container-highest/60 object-contain p-0.5 2xl:h-9 2xl:w-9"
      />
    );
  }
  return (
    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-outline-variant/30 bg-surface-container-highest font-title-code text-[10px] font-bold text-on-surface-variant 2xl:h-9 2xl:w-9 2xl:text-[11px]">
      {sigla}
    </span>
  );
}

function HeroTelemetryDeck({
  onlineTotal,
  emJogoTotal,
  variacao,
  topJogos,
  destaque,
  confrontoReserva,
}: {
  onlineTotal: number | null;
  emJogoTotal: number | null;
  variacao: number | null | undefined;
  topJogos: MaisJogadoSteam[];
  destaque: DestaqueConfronto | null;
  confrontoReserva: ConfrontoAoVivo | null;
}) {
  const { t } = useTranslation();
  const top3 = topJogos.slice(0, 3);
  const maximoTop = top3[0]?.jogadores_agora || 1;
  const partida = destaque ?? confrontoReserva;
  const probA = destaque ? Math.round(destaque.probabilidade_a * 100) : null;
  const probB = probA !== null ? 100 - probA : null;
  const subiu = (variacao ?? 0) >= 0;

  return (
    <div
      className="relative w-full"
      style={{
        transform: "translate3d(calc(var(--mx, 0) * -14px), calc(var(--my, 0) * -10px), 0)",
      }}
    >
      {/* Brilho ambiente atras do deck */}
      <div
        className="pointer-events-none absolute -inset-4 rounded-3xl bg-gradient-to-tr from-primary-container/20 via-tertiary-container/10 to-secondary-fixed-dim/15 opacity-80 blur-2xl"
        aria-hidden
      />

      <div className="deck-flutuante relative overflow-hidden rounded-2xl border border-outline-variant/35 bg-surface-container-low/90 p-space-base shadow-[0_24px_70px_-15px_rgba(0,0,0,0.75)] backdrop-blur-xl sm:p-space-lg 2xl:p-7 min-[2200px]:p-8">
        {/* Linha luminosa superior do painel */}
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-primary-container/70 to-transparent" aria-hidden />

        {/* Cabecalho do deck */}
        <div className="flex items-center justify-between gap-space-sm border-b border-outline-variant/25 pb-space-sm">
          <div className="flex min-w-0 items-center gap-space-xs">
            <span className="h-2 w-2 shrink-0 rounded-full bg-primary-container" aria-hidden />
            <span className="h-2 w-2 shrink-0 rounded-full bg-tertiary-container" aria-hidden />
            <span className="h-2 w-2 shrink-0 rounded-full bg-secondary" aria-hidden />
            <span className="ml-space-xs min-w-0 truncate font-label-caps text-label-caps uppercase tracking-widest text-outline">
              {t("painel.telemetryDeck")}
            </span>
          </div>
          <span className="inline-flex shrink-0 items-center gap-space-xxs whitespace-nowrap rounded border border-tertiary-container/30 bg-tertiary-container/10 px-space-xs py-[2px] font-badge-status text-badge-status uppercase text-tertiary">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-tertiary-container" aria-hidden />
            VALVE · {t("painel.aoVivo")}
          </span>
        </div>

        {/* Bloco A: Pulso ao vivo da Steam */}
        <div className="mt-space-md rounded-xl border border-outline-variant/20 bg-surface-container-lowest/80 p-space-md">
          <div className="flex items-center justify-between gap-space-xs">
            <span className="font-label-caps text-label-caps uppercase tracking-widest text-outline">
              {t("painel.kpis.usuariosSimultaneos")}
            </span>
            {variacao !== null && variacao !== undefined && (
              <span
                className={`inline-flex items-center gap-0.5 rounded px-space-xs py-[2px] font-title-code text-[11px] tabular-nums ${
                  subiu ? "bg-tertiary-container/15 text-tertiary" : "bg-error/15 text-error"
                }`}
              >
                <Icone nome={subiu ? "arrow_upward" : "arrow_downward"} className="text-[13px]" />
                {subiu ? "+" : ""}
                {variacao.toFixed(1)}%
              </span>
            )}
          </div>

          <div className="mt-space-xs flex flex-wrap items-baseline justify-between gap-space-sm">
            <span className="font-headline-kpi text-[clamp(1.5rem,1.2rem+1.4vw,2rem)] font-bold tabular-nums tracking-tight text-primary 2xl:text-[2.5rem] min-[2200px]:text-[2.85rem]">
              {onlineTotal === null ? "—" : fmtNumero(Math.round(onlineTotal))}
            </span>
            <span className="font-title-code text-body-sm tabular-nums text-tertiary 2xl:text-[14px]">
              {emJogoTotal === null ? "—" : fmtNumero(Math.round(emJogoTotal))}{" "}
              <span className="text-on-surface-variant">{t("painel.kpis.dentroDeUmJogo")}</span>
            </span>
          </div>

          {/* Silhueta animada de pulso */}
          <svg viewBox="0 0 260 32" className="mt-space-sm h-7 w-full overflow-visible text-primary-container 2xl:h-10" aria-hidden>
            <defs>
              <linearGradient id="pulsoHomeGrad" x1="0" x2="1" y1="0" y2="0">
                <stop offset="0%" stopColor="#5a8cff" stopOpacity="0.25" />
                <stop offset="55%" stopColor="#a9c2ff" stopOpacity="0.95" />
                <stop offset="100%" stopColor="#40d19e" stopOpacity="0.95" />
              </linearGradient>
            </defs>
            <path
              d="M 0 22 L 28 20 L 52 24 L 78 16 L 104 19 L 130 11 L 156 15 L 182 8 L 208 13 L 234 6 L 260 9"
              fill="none"
              stroke="url(#pulsoHomeGrad)"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <circle cx="260" cy="9" r="3.5" fill="#40d19e">
              <animate attributeName="r" values="3;5.5;3" dur="2.2s" repeatCount="indefinite" />
              <animate attributeName="opacity" values="1;0.45;1" dur="2.2s" repeatCount="indefinite" />
            </circle>
          </svg>
        </div>

        {/* Bloco B: Top 3 mais jogados agora */}
        <div className="mt-space-md space-y-space-xs">
          <div className="flex items-center justify-between gap-space-xs font-label-caps text-label-caps uppercase tracking-widest text-outline">
            <span className="min-w-0 truncate">{t("painel.top100.titulo")}</span>
            <span className="shrink-0 whitespace-nowrap text-primary">{t("painel.top100.aoVivo")}</span>
          </div>

          {top3.length > 0 ? (
            <div className="space-y-space-xs">
              {top3.map((jogo, indice) => {
                const largura = Math.max(12, Math.round((jogo.jogadores_agora / maximoTop) * 100));
                return (
                  <Link
                    key={jogo.app_id}
                    to={`/steam/${jogo.app_id}`}
                    className="group flex items-center gap-space-sm rounded-lg border border-outline-variant/15 bg-surface-container/70 px-space-sm py-space-xs transition-colors hover:border-primary-container/40 hover:bg-surface-container-high 2xl:px-space-md 2xl:py-2.5"
                  >
                    <span className="w-5 shrink-0 font-title-code text-body-sm tabular-nums text-outline">
                      0{indice + 1}
                    </span>
                    <CapaJogo
                      appId={jogo.app_id}
                      nome={jogo.nome ?? `App ${jogo.app_id}`}
                      className="h-7 w-12 shrink-0 rounded object-cover 2xl:h-10 2xl:w-[4.5rem]"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-space-xs">
                        <span className="truncate font-body-sm text-body-sm font-semibold text-on-surface group-hover:text-primary 2xl:text-[14px]">
                          {jogo.nome ?? `App ${jogo.app_id}`}
                        </span>
                        <span className="shrink-0 font-title-code text-body-sm tabular-nums text-tertiary 2xl:text-[14px]">
                          {fmtCurto(jogo.jogadores_agora)}
                        </span>
                      </div>
                      <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-surface-container-lowest">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-primary-container to-tertiary-container transition-all duration-700"
                          style={{ width: `${largura}%` }}
                        />
                      </div>
                    </div>
                  </Link>
                );
              })}
            </div>
          ) : (
            <div className="space-y-space-xs">
              {[0, 1, 2].map((n) => (
                <div key={n} className="h-10 animate-pulse rounded-lg bg-surface-container/70" />
              ))}
            </div>
          )}
        </div>

        {/* Bloco C: Confronto de E-Sports em destaque */}
        {partida && (
          <Link
            to={destaque ? `/esports/${partida.jogo}/previsao` : `/esports/${partida.jogo}/partidas`}
            className="mt-space-md block rounded-xl border border-outline-variant/25 bg-surface-container-lowest/85 p-space-sm transition-colors hover:border-primary-container/45 2xl:p-space-base"
          >
            <div className="flex items-center justify-between gap-space-xs font-label-caps text-label-caps uppercase tracking-widest">
              <span className="flex min-w-0 items-center gap-space-xs text-outline">
                <span
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ background: corDoJogo(partida.jogo) }}
                  aria-hidden
                />
                <span className="truncate">{partida.jogo_nome} · {partida.torneio ?? t("nav.itens.esports")}</span>
              </span>
              <span className={partida.ao_vivo ? "shrink-0 text-error" : "shrink-0 text-primary"}>
                {partida.ao_vivo ? t("home.aoVivoAgora") : fmtQuando(partida.inicio_previsto)}
              </span>
            </div>

            <div className="mt-space-sm flex items-center justify-between gap-space-sm">
              <div className="flex min-w-0 flex-1 items-center gap-space-xs">
                <EscudoEquipe logo={partida.equipe_a_logo} nome={partida.equipe_a_nome} tag={partida.equipe_a_tag} />
                <span className="truncate font-title-code text-title-code text-on-surface 2xl:text-[15px]">
                  {partida.equipe_a_nome}
                </span>
              </div>

              <span className="shrink-0 font-label-caps text-label-caps text-outline">VS</span>

              <div className="flex min-w-0 flex-1 items-center justify-end gap-space-xs text-right">
                <span className="truncate font-title-code text-title-code text-on-surface 2xl:text-[15px]">
                  {partida.equipe_b_nome}
                </span>
                <EscudoEquipe logo={partida.equipe_b_logo} nome={partida.equipe_b_nome} tag={partida.equipe_b_tag} />
              </div>
            </div>

            {probA !== null && probB !== null && (
              <div className="mt-space-sm">
                <div className="flex justify-between font-title-code text-[11px] tabular-nums">
                  <span className="text-primary">{probA}%</span>
                  <span className="font-label-caps text-[10px] uppercase tracking-widest text-outline">ML</span>
                  <span className="text-secondary">{probB}%</span>
                </div>
                <div className="mt-1 flex h-1.5 w-full overflow-hidden rounded-full bg-surface-container-highest 2xl:h-2">
                  <div className="bg-primary-container transition-all duration-700" style={{ width: `${probA}%` }} />
                  <div className="bg-secondary transition-all duration-700" style={{ width: `${probB}%` }} />
                </div>
              </div>
            )}
          </Link>
        )}
      </div>
    </div>
  );
}

function Secao({
  eyebrow,
  titulo,
  children,
  className = "",
  id,
}: {
  eyebrow: string;
  titulo: ReactNode;
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  const [ref, visivel] = useVisivel<HTMLElement>();
  return (
    <section
      ref={ref}
      id={id}
      className={`mx-auto w-full max-w-6xl px-space-base py-space-3xl transition-all duration-700 sm:px-space-lg 2xl:max-w-[1680px] 2xl:px-space-2xl min-[2200px]:max-w-[2080px] ${
        visivel ? "translate-y-0 opacity-100" : "translate-y-6 opacity-0"
      } ${className}`}
    >
      <div className="mb-space-xl flex flex-col items-center gap-space-xs text-center">
        <span className="inline-flex items-center gap-space-xs rounded-full border border-outline-variant/30 bg-surface-container-low/80 px-space-md py-1 font-label-caps text-label-caps uppercase tracking-[0.2em] text-primary">
          {eyebrow}
        </span>
        <h2 className="max-w-2xl text-balance font-display-hero text-[clamp(1.6rem,1.1rem+2vw,2.5rem)] font-bold leading-tight tracking-tight text-on-surface 2xl:max-w-4xl 2xl:text-[3rem]">
          {titulo}
        </h2>
      </div>
      {children}
    </section>
  );
}

const TAMANHO_PAREDE = 10;

export function HomePagina() {
  const { t } = useTranslation();
  const heroRef = useParalaxeMouse<HTMLDivElement>();
  const geral = useVisaoGeral();
  const maisJogados = useMaisJogadosSteam(30);
  const destaques = useDestaquesHome();
  const [capasFalhas, setCapasFalhas] = useState<Set<number>>(new Set());

  const jogosSteam = useContagem(geral.data?.jogos_steam);
  const partidas = useContagem(geral.data?.partidas);
  const jogadores = useContagem(geral.data?.jogadores);
  const naSteamAgora = useContagem(geral.data?.steam_usuarios_online);
  const emJogoAgora = useContagem(geral.data?.steam_usuarios_em_jogo);

  const aoVivo = destaques.data?.ao_vivo ?? [];
  const destaque = destaques.data?.destaque ?? null;
  const capas = useMemo(
    () => (maisJogados.data ?? []).filter((j) => !capasFalhas.has(j.app_id)).slice(0, TAMANHO_PAREDE),
    [maisJogados.data, capasFalhas],
  );

  return (
    <div className="min-h-screen overflow-x-clip bg-background font-body-md text-body-md text-on-surface antialiased selection:bg-primary-container selection:text-on-primary-container">
      {/* ==================== BARRA SUPERIOR DA VITRINE ==================== */}
      <header className="sticky top-0 z-50 border-b border-outline-variant/25 bg-surface-container-lowest/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-space-sm px-space-base sm:px-space-lg 2xl:h-20 2xl:max-w-[1680px] 2xl:px-space-2xl min-[2200px]:max-w-[2080px]">
          <div className="flex items-center gap-space-sm">
            <Link to="/" className="flex items-center gap-space-sm">
              <img src="/logo-icone.png" alt="PlayDB" className="h-7 w-7 object-contain 2xl:h-9 2xl:w-9" />
              <span className="font-title-code text-title-code font-semibold uppercase tracking-wider text-primary 2xl:text-[15px]">
                PlayDB
              </span>
            </Link>
            <span className="hidden items-center gap-space-xxs rounded-full border border-tertiary-container/30 bg-tertiary-container/10 px-space-xs py-[2px] font-badge-status text-badge-status uppercase text-tertiary sm:inline-flex">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-tertiary-container" aria-hidden />
              {t("painel.aoVivo")}
            </span>
          </div>

          <nav className="hidden items-center gap-space-lg font-title-code text-title-code text-on-surface-variant md:flex 2xl:gap-space-xl 2xl:text-[15px]">
            <Link to="/catalogo/steam" className="transition-colors hover:text-on-surface">
              {t("nav.inferior.catalogo")}
            </Link>
            <Link to="/ofertas" className="transition-colors hover:text-primary">
              {t("nav.itens.ofertas")}
            </Link>
            <Link to="/esports" className="transition-colors hover:text-on-surface">
              {t("nav.inferior.esports")}
            </Link>
            <Link to="/assistente" className="transition-colors hover:text-on-surface">
              {t("nav.inferior.ia")}
            </Link>
          </nav>

          <div className="flex items-center gap-space-xs sm:gap-space-sm">
            <SeletorIdioma compacto />
            <a
              href="/mobile.html"
              title={t("nav.apkMobile")}
              className="hidden h-9 w-9 items-center justify-center rounded-lg text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface sm:flex"
            >
              <Icone nome="install_mobile" className="text-[19px]" />
            </a>
            <Link
              to="/painel"
              className="botao-brilho inline-flex items-center gap-space-xxs rounded-lg bg-primary-container px-space-md py-space-xs font-title-code text-title-code font-semibold text-on-primary shadow-[0_0_24px_-6px_rgba(90,140,255,0.75)] transition-all hover:brightness-110 2xl:px-space-lg 2xl:py-2.5 2xl:text-[14px]"
            >
              <span>{t("home.ctaEntrarPainel")}</span>
              <Icone nome="arrow_forward" className="hidden text-[16px] sm:inline" />
            </Link>
          </div>
        </div>
      </header>

      {/* ==================== HERÓI COM DECK AO VIVO ==================== */}
      <div ref={heroRef} className="relative isolate overflow-hidden">
        {/* Grade HUD, orbs ambientes e rede de particulas */}
        <div className="grade-hud pointer-events-none absolute inset-0" aria-hidden />
        <div
          className="orb-flutuante pointer-events-none absolute -left-24 top-10 h-80 w-80 rounded-full bg-primary-container/20 blur-[110px] 2xl:h-[32rem] 2xl:w-[32rem]"
          aria-hidden
        />
        <div
          className="orb-flutuante-lento pointer-events-none absolute -right-24 bottom-12 h-96 w-96 rounded-full bg-tertiary-container/15 blur-[120px] 2xl:h-[36rem] 2xl:w-[36rem]"
          aria-hidden
        />
        <div
          className="orb-flutuante pointer-events-none absolute left-1/2 top-1/3 h-64 w-64 -translate-x-1/2 rounded-full bg-secondary-fixed-dim/10 blur-[110px]"
          aria-hidden
        />
        <FundoParticulas className="absolute inset-0 h-full w-full opacity-80" />
        <div className="varredura-hud pointer-events-none absolute inset-x-0 top-0 h-24 opacity-60" aria-hidden />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-32 bg-gradient-to-b from-transparent to-background" aria-hidden />

        <div className="relative z-10 mx-auto flex min-h-[calc(100dvh-4rem)] max-w-7xl flex-col justify-center px-space-base py-space-2xl sm:px-space-lg lg:py-space-3xl 2xl:min-h-[min(calc(100dvh-5rem),1180px)] 2xl:max-w-[1680px] 2xl:px-space-2xl min-[2200px]:max-w-[2080px]">
          <div className="grid grid-cols-1 items-center gap-space-xl lg:grid-cols-12 lg:gap-space-2xl 2xl:gap-16">
            {/* Coluna esquerda: narrativa + CTAs */}
            <div
              className="flex flex-col items-center gap-space-base text-center lg:col-span-7 lg:items-start lg:text-left"
              style={{
                transform: "translate3d(calc(var(--mx, 0) * 8px), calc(var(--my, 0) * 6px), 0)",
              }}
            >
              <div className="entrada-subir flex items-center gap-space-sm">
                <img
                  src="/logo-completo.png"
                  alt="PlayDB"
                  className="h-14 w-auto drop-shadow-[0_0_32px_rgba(90,140,255,0.4)] sm:h-16 2xl:h-20 min-[2200px]:h-24"
                />
              </div>

              <span
                className="entrada-subir inline-flex items-center gap-space-xs rounded-full border border-primary-container/35 bg-surface-container-lowest/80 px-space-md py-space-xs font-title-code text-[12px] uppercase tracking-widest text-primary backdrop-blur-md 2xl:px-space-lg 2xl:py-2 2xl:text-[13px]"
                style={{ animationDelay: "70ms" }}
              >
                <span className="h-2 w-2 animate-pulse rounded-full bg-tertiary-container" aria-hidden />
                {t("home.eyebrow")}
              </span>

              <h1
                className="entrada-subir text-balance font-display-hero text-[clamp(2.25rem,1.35rem+4.2vw,4.25rem)] font-bold leading-[1.04] tracking-tight text-on-surface 2xl:text-[clamp(4rem,2.4rem+2.1vw,5.75rem)]"
                style={{ animationDelay: "140ms" }}
              >
                {t("home.titulo1")}{" "}
                <span className="texto-gradiente-animado bg-gradient-to-r from-primary via-primary-fixed to-tertiary bg-clip-text text-transparent">
                  {t("home.tituloDestaque")}
                </span>
              </h1>

              <p
                className="entrada-subir max-w-2xl text-balance font-body-lg text-body-lg text-on-surface-variant 2xl:max-w-3xl 2xl:text-[19px] 2xl:leading-8 min-[2200px]:text-[21px] min-[2200px]:leading-9"
                style={{ animationDelay: "210ms" }}
              >
                {t("home.descricao")}
              </p>

              <div
                className="entrada-subir mt-space-xs flex flex-wrap items-center justify-center gap-space-sm lg:justify-start"
                style={{ animationDelay: "280ms" }}
              >
                <Link
                  to="/painel"
                  className="botao-brilho group inline-flex items-center gap-space-xs rounded-lg bg-primary-container px-space-lg py-space-sm font-title-code text-title-code font-semibold text-on-primary shadow-[0_0_36px_-6px_rgba(90,140,255,0.75)] transition-all hover:brightness-110 2xl:px-7 2xl:py-3.5 2xl:text-[15px]"
                >
                  {t("home.ctaEntrarPainel")}
                  <Icone
                    nome="arrow_forward"
                    className="text-[18px] transition-transform group-hover:translate-x-1"
                  />
                </Link>
                <Link
                  to="/assistente"
                  className="inline-flex items-center gap-space-xs rounded-lg border border-outline-variant/50 bg-surface-container-low/70 px-space-lg py-space-sm font-title-code text-title-code text-on-surface backdrop-blur-sm transition-colors hover:border-primary-container/60 hover:bg-surface-container 2xl:px-7 2xl:py-3.5 2xl:text-[15px]"
                >
                  <Icone nome="smart_toy" className="text-[18px] text-primary" />
                  {t("home.ctaFalarAssistente")}
                </Link>
                <Link
                  to="/ofertas"
                  className="inline-flex items-center gap-space-xs rounded-lg border border-tertiary-container/30 bg-tertiary-container/10 px-space-md py-space-sm font-title-code text-title-code text-tertiary transition-colors hover:border-tertiary-container/60 hover:bg-tertiary-container/20 2xl:px-6 2xl:py-3.5 2xl:text-[15px]"
                >
                  <Icone nome="local_offer" className="text-[17px]" />
                  {t("nav.itens.ofertas")}
                </Link>
              </div>
            </div>

            {/* Coluna direita: Deck de telemetria ao vivo */}
            <div className="entrada-subir lg:col-span-5" style={{ animationDelay: "220ms" }}>
              <HeroTelemetryDeck
                onlineTotal={naSteamAgora}
                emJogoTotal={emJogoAgora}
                variacao={geral.data?.steam_usuarios_online_variacao}
                topJogos={maisJogados.data ?? []}
                destaque={destaque}
                confrontoReserva={aoVivo[0] ?? null}
              />
            </div>
          </div>

          {/* 4 cartoes HUD de escala da base */}
          <div className="mt-space-2xl grid grid-cols-2 gap-space-sm sm:gap-space-base lg:grid-cols-4 2xl:mt-14 2xl:gap-space-lg">
            <CartaoEstatistica
              icone="videogame_asset"
              valor={jogosSteam}
              rotulo={t("home.estatisticas.jogosMonitorados")}
              barraClasse="bg-primary-container"
              corTexto="text-primary"
            />
            <CartaoEstatistica
              icone="emoji_events"
              valor={partidas}
              rotulo={t("home.estatisticas.partidasColetadas")}
              barraClasse="bg-tertiary-container"
              corTexto="text-tertiary"
            />
            <CartaoEstatistica
              icone="group"
              valor={jogadores}
              rotulo={t("home.estatisticas.jogadoresMapeados")}
              barraClasse="bg-secondary"
              corTexto="text-secondary"
            />
            <CartaoEstatistica
              icone="bolt"
              valor={naSteamAgora}
              rotulo={t("home.estatisticas.naSteamAgora")}
              barraClasse="bg-primary"
              corTexto="text-primary"
            />
          </div>

          <div className="mt-space-xl flex justify-center">
            <a
              href="#cobertura"
              className="dica-rolar inline-flex items-center gap-space-xs rounded-full border border-outline-variant/40 bg-surface-container-lowest/85 px-space-md py-space-xs font-label-caps text-label-caps uppercase tracking-widest text-on-surface-variant backdrop-blur-sm transition-colors hover:border-primary-container/50 hover:text-on-surface"
              aria-label={t("home.rolarAriaLabel")}
            >
              <span>{t("home.rolarParaVerMais")}</span>
              <Icone nome="expand_more" className="text-[18px] text-primary" />
            </a>
          </div>
        </div>
      </div>

      {/* ==================== TICKER AO VIVO ==================== */}
      {aoVivo.length > 0 && (
        <div className="border-y border-outline-variant/25 bg-surface-container-lowest/80 py-space-sm">
          <div
            className="rolagem-discreta overflow-hidden"
            style={{
              maskImage: "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)",
            }}
          >
            <div className="ticker-fita inline-flex gap-space-sm whitespace-nowrap font-title-code text-title-code text-on-surface-variant">
              {[...aoVivo, ...aoVivo].map((c, i) => (
                <Link
                  key={`${c.id_externo}-${i}`}
                  to={`/esports/${c.jogo}/partidas`}
                  className="inline-flex items-center gap-space-xs rounded-full border border-outline-variant/30 bg-surface-container-low/80 px-space-md py-1 transition-colors hover:border-primary-container/50 hover:text-on-surface"
                >
                  <span
                    className={`h-2 w-2 rounded-full ${c.ao_vivo ? "animate-pulse" : ""}`}
                    style={{ background: corDoJogo(c.jogo) }}
                    aria-hidden
                  />
                  <span className="font-semibold text-on-surface">{c.equipe_a_nome}</span>
                  <span className="text-outline">vs</span>
                  <span className="font-semibold text-on-surface">{c.equipe_b_nome}</span>
                  <span className={c.ao_vivo ? "text-tertiary" : "text-outline"}>
                    {c.ao_vivo ? `· ${t("home.aoVivoAgora")}` : `· ${fmtQuando(c.inicio_previsto)}`}
                  </span>
                </Link>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ==================== PILARES ==================== */}
      <Secao
        id="cobertura"
        eyebrow={t("home.pilares.eyebrow")}
        titulo={
          <>
            {t("home.pilares.tituloPrefixo")}
            <span className="text-primary">{t("home.pilares.tituloDestaque")}</span>
            {t("home.pilares.tituloSufixo")}
          </>
        }
      >
        <div className="grid grid-cols-1 gap-space-base sm:grid-cols-2 2xl:grid-cols-4 2xl:gap-space-lg">
          {PILARES.map((pilar, i) => {
            const cor = CORES_PILAR[pilar.cor];
            return (
              <Link
                key={pilar.chave}
                to={pilar.destino}
                onMouseMove={aoTiltarCartao}
                onMouseLeave={aoDestiltarCartao}
                className={`group relative overflow-hidden rounded-2xl border border-outline-variant/25 bg-surface-container-low/90 p-space-lg transition-[border-color,box-shadow] duration-300 will-change-transform ${cor.anel}`}
                style={{ transitionDelay: `${i * 50}ms` }}
              >
                <span
                  className={`pointer-events-none absolute -right-12 -top-12 h-44 w-44 rounded-full opacity-0 blur-3xl transition-opacity duration-500 group-hover:opacity-100 ${cor.glow}`}
                  aria-hidden
                />
                <div className="relative flex flex-col gap-space-sm">
                  <div className="flex items-center justify-between gap-space-sm">
                    <span className={`flex h-11 w-11 items-center justify-center rounded-xl border ${cor.caixa}`}>
                      <Icone nome={pilar.icone} className="text-[24px]" />
                    </span>
                    <div className="flex items-center gap-space-xs">
                      <span className="font-title-code text-body-sm text-outline">{pilar.codigo}</span>
                      <span className={`rounded border border-outline-variant/30 bg-surface-container-highest/70 px-space-xs py-[2px] font-badge-status text-badge-status ${cor.texto}`}>
                        {pilar.selo}
                      </span>
                    </div>
                  </div>
                  <h3 className="mt-space-xs font-headline-md text-headline-md font-semibold text-on-surface">
                    {t(`home.pilares.${pilar.chave}.titulo`)}
                  </h3>
                  <p className="font-body-md text-body-md text-on-surface-variant">
                    {t(`home.pilares.${pilar.chave}.descricao`)}
                  </p>
                  <span className={`mt-space-xs inline-flex items-center gap-space-xxs font-title-code text-title-code ${cor.texto}`}>
                    {t("home.pilares.explorar")}
                    <Icone
                      nome="arrow_forward"
                      className="text-[16px] transition-transform group-hover:translate-x-1"
                    />
                  </span>
                </div>
              </Link>
            );
          })}
        </div>
      </Secao>

      {/* ==================== PAREDE DE CAPAS (PROVA REAL) ==================== */}
      <Secao
        eyebrow={t("home.provaReal.eyebrow")}
        titulo={
          <>
            {t("home.provaReal.tituloPrefixo")}
            <span className="text-tertiary">{t("home.provaReal.tituloDestaque")}</span>
            {t("home.provaReal.tituloSufixo")}
          </>
        }
        className="overflow-visible"
      >
        {capas.length > 0 ? (
          <div
            className="mx-auto grid max-w-5xl grid-cols-2 gap-space-base py-space-sm sm:grid-cols-3 md:grid-cols-5 2xl:max-w-[1680px] 2xl:gap-space-lg min-[2200px]:max-w-[2080px]"
            style={{ perspective: "1200px" }}
          >
            {capas.map((jogo, i) => {
              const angulo = ANGULOS_PAREDE[i % ANGULOS_PAREDE.length];
              return (
                <div
                  key={jogo.app_id}
                  className="group transition-transform duration-300 hover:z-10 hover:!rotate-0 hover:scale-105"
                  style={{ transform: `rotate(${angulo}deg)` }}
                >
                  <Link
                    to={`/steam/${jogo.app_id}`}
                    className="capa-flutuante flex flex-col items-center gap-space-xs rounded-xl border border-outline-variant/25 bg-surface-container-low/90 p-space-sm shadow-xl shadow-black/40 backdrop-blur-sm transition-colors group-hover:border-primary-container/60 group-hover:bg-surface-container"
                    style={{ animationDelay: `${i * 0.3}s` }}
                  >
                    <CapaJogo
                      appId={jogo.app_id}
                      nome={jogo.nome ?? `App ${jogo.app_id}`}
                      className="aspect-[231/87] w-full rounded-md object-cover shadow-md shadow-black/40"
                      aoFalhar={() =>
                        setCapasFalhas((atual) => new Set(atual).add(jogo.app_id))
                      }
                    />
                    <span className="w-full truncate text-center font-title-code text-body-sm text-on-surface group-hover:text-primary">
                      {jogo.nome ?? `App ${jogo.app_id}`}
                    </span>
                    <span className="inline-flex items-center gap-1 font-title-code text-[11px] tabular-nums text-tertiary">
                      <span className="h-1.5 w-1.5 rounded-full bg-tertiary-container" aria-hidden />
                      {t("home.provaReal.jogando", { contagem: fmtNumero(jogo.jogadores_agora) })}
                    </span>
                  </Link>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-center font-body-md text-body-md text-outline">
            {t("home.provaReal.aguardando")}
          </p>
        )}
      </Secao>

      {/* ==================== CHAMADA FINAL ==================== */}
      <div className="px-space-base pb-space-3xl pt-space-lg sm:px-space-lg">
        <div className="relative mx-auto flex w-full max-w-5xl flex-col items-center gap-space-base overflow-hidden rounded-2xl border border-primary-container/30 bg-surface-container-low/85 px-space-lg py-space-3xl text-center shadow-[0_24px_80px_-24px_rgba(90,140,255,0.35)] backdrop-blur-md 2xl:max-w-[1520px] 2xl:py-16 min-[2200px]:max-w-[1800px]">
          <div
            className="pointer-events-none absolute -top-24 left-1/2 h-56 w-96 -translate-x-1/2 rounded-full bg-primary-container/20 blur-[90px]"
            aria-hidden
          />
          <h2 className="relative font-display-hero text-[clamp(1.5rem,1rem+2.2vw,2.5rem)] font-bold leading-tight text-on-surface">
            {t("home.chamadaFinal.titulo1")}{" "}
            <span className="text-primary">{t("home.chamadaFinal.tituloDestaque")}</span>
          </h2>
          <p className="relative max-w-xl font-body-lg text-body-lg text-on-surface-variant">
            {t("home.chamadaFinal.descricao")}
          </p>
          <div className="relative mt-space-xs flex flex-wrap items-center justify-center gap-space-sm">
            <Link
              to="/painel"
              className="botao-brilho group inline-flex items-center gap-space-xs rounded-lg bg-primary-container px-space-lg py-space-sm font-title-code text-title-code font-semibold text-on-primary shadow-[0_0_28px_-6px_rgba(90,140,255,0.75)] transition-all hover:brightness-110"
            >
              {t("home.ctaEntrarPainel")}
              <Icone
                nome="arrow_forward"
                className="text-[18px] transition-transform group-hover:translate-x-1"
              />
            </Link>
            <a
              href="/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-space-xs rounded-lg border border-outline-variant/50 bg-surface-container/60 px-space-lg py-space-sm font-title-code text-title-code text-on-surface-variant transition-colors hover:border-outline hover:text-on-surface"
            >
              <Icone nome="menu_book" className="text-[18px]" />
              {t("home.chamadaFinal.documentacao")}
            </a>
            <a
              href="/mobile.html"
              className="inline-flex items-center gap-space-xs rounded-lg border border-outline-variant/50 bg-surface-container/60 px-space-lg py-space-sm font-title-code text-title-code text-on-surface-variant transition-colors hover:border-outline hover:text-on-surface"
            >
              <Icone nome="install_mobile" className="text-[18px] text-tertiary" />
              {t("nav.apkMobile")}
            </a>
          </div>
          <p className="relative mt-space-lg font-label-caps text-label-caps uppercase tracking-widest text-outline">
            {t("home.chamadaFinal.rodape")}
          </p>
        </div>
      </div>
    </div>
  );
}


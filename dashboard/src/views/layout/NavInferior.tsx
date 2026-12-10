import { NavLink } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Icone } from "@views/componentes/base";

interface ItemInferior {
  rota: string;
  chave: string;
  icone: string;
  prefixo?: boolean;
}

const ITENS_ESQUERDA: ItemInferior[] = [
  { rota: "/painel", chave: "geral", icone: "space_dashboard" },
  { rota: "/catalogo", chave: "catalogo", icone: "sports_esports", prefixo: true },
];

const ITENS_DIREITA: ItemInferior[] = [
  { rota: "/esports", chave: "esports", icone: "emoji_events", prefixo: true },
  { rota: "/assistente", chave: "ia", icone: "smart_toy" },
  { rota: "/perfil", chave: "perfil", icone: "account_circle" },
];

function Item({ item }: { item: ItemInferior }) {
  const { t } = useTranslation();
  return (
    <NavLink
      to={item.rota}
      end={!item.prefixo}
      className={({ isActive }) => [
        "flex min-w-0 flex-1 flex-col items-center justify-center gap-1 rounded-2xl px-0.5 py-1.5 font-badge-status text-[9px] uppercase leading-none tracking-normal transition-colors sm:px-1 sm:text-[10px] sm:tracking-wide",
        isActive ? "text-primary" : "text-on-surface-variant hover:text-on-surface",
      ].join(" ")}
    >
      {() => (
        <>
          <Icone nome={item.icone} className="text-[20px] leading-none" />
          <span className="max-w-full truncate whitespace-nowrap leading-none">
            {t(`nav.inferior.${item.chave}`)}
          </span>
        </>
      )}
    </NavLink>
  );
}

export function NavInferior() {
  const { t } = useTranslation();
  return (
    <nav className="fixed inset-x-0 bottom-0 z-50 px-2 pb-[calc(env(safe-area-inset-bottom)+0.625rem)] sm:px-3 md:hidden" aria-label={t("nav.navegacaoPrincipal")}>
      <div className="mx-auto flex max-w-md items-center justify-between gap-0.5 rounded-[1.75rem] border border-white/10 bg-surface-container-lowest/90 px-1.5 py-1.5 shadow-[0_12px_40px_rgba(0,0,0,0.5)] backdrop-blur-xl sm:gap-1 sm:px-2">
        {ITENS_ESQUERDA.map((item) => <Item key={item.chave} item={item} />)}
        <NavLink to="/ofertas" aria-label={t("nav.itens.ofertas")} className={({ isActive }) => [
          "flex h-11 w-11 shrink-0 items-center justify-center rounded-full border-[3px] border-background shadow-lg transition-transform active:scale-95 sm:h-12 sm:w-12 sm:border-4 sm:hover:scale-105",
          isActive ? "bg-primary text-on-primary" : "bg-primary-container text-on-primary-container",
        ].join(" ")}>
          <Icone nome="local_offer" className="text-[22px] sm:text-[24px]" />
        </NavLink>
        {ITENS_DIREITA.map((item) => <Item key={item.chave} item={item} />)}
      </div>
    </nav>
  );
}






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
        "flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-full px-1 py-2 font-badge-status text-[9px] uppercase tracking-wide transition-all",
        isActive ? "text-primary" : "text-on-surface-variant hover:text-on-surface",
      ].join(" ")}
    >
      {({ isActive }) => <><Icone nome={item.icone} className={isActive ? "text-[21px]" : "text-[20px]"} />{t(`nav.inferior.${item.chave}`)}</>}
    </NavLink>
  );
}

export function NavInferior() {
  const { t } = useTranslation();
  return (
    <nav className="fixed inset-x-0 bottom-0 z-50 px-3 pb-[calc(env(safe-area-inset-bottom)+0.75rem)] md:hidden" aria-label={t("nav.navegacaoPrincipal")}>
      <div className="mx-auto flex max-w-md items-center gap-1 rounded-[2rem] border border-white/10 bg-surface-container-lowest/80 px-2 py-1.5 shadow-[0_12px_40px_rgba(0,0,0,0.45)] backdrop-blur-xl">
        {ITENS_ESQUERDA.map((item) => <Item key={item.chave} item={item} />)}
        <NavLink to="/ofertas" aria-label={t("nav.itens.ofertas")} className={({ isActive }) => [
          "flex h-12 w-12 shrink-0 items-center justify-center rounded-full border-4 border-background shadow-lg transition-transform hover:scale-105",
          isActive ? "bg-primary text-on-primary" : "bg-primary-container text-on-primary-container",
        ].join(" ")}>
          <Icone nome="local_offer" className="text-[25px]" />
        </NavLink>
        {ITENS_DIREITA.map((item) => <Item key={item.chave} item={item} />)}
      </div>
    </nav>
  );
}






/**
 * A casca do painel: trilho lateral, barra superior, nav inferior e o `<main>`
 * que reserva espaÃ§o para os trÃªs.
 *
 * Existe separado do `App.tsx` porque a Home (`/`) parou de usar essa casca -
 * ela Ã© a landing cinematogrÃ¡fica, tela cheia, sem nada de navegaÃ§Ã£o de
 * instrumento. Toda rota que Ã‰ o painel entra como filha de
 * `<Route element={<LayoutDashboard />}>`, e o `<Outlet />` Ã© onde ela
 * desenha.
 */

import { Outlet } from "react-router-dom";

import { BarraSuperior } from "./BarraSuperior";
import { NavInferior } from "./NavInferior";


export function LayoutDashboard() {
  return (
    // `overflow-x-clip`: rede de seguranÃ§a contra um SVG decorativo ou um
    // nÃºmero grande que vaze uns pixels e cause rolagem lateral no celular.
    // NÃ£o afeta os contÃªineres de tabela, que rolam por conta prÃ³pria.
    <div className="min-h-screen overflow-x-clip bg-background font-body-md text-body-md text-on-surface antialiased selection:bg-primary-container selection:text-on-primary-container">
      <BarraSuperior />

      {/* pt-16 abre espaco para a barra superior fixa; o pb extra no mobile
          abre espaco para a NavInferior (que nÃ£o existe no desktop); lg:pl-60
          abre espaco para o trilho lateral. */}
      <main className="mx-auto w-full max-w-[2240px] space-y-space-xl px-space-base pb-[calc(8rem+env(safe-area-inset-bottom)+1rem)] pt-[calc(4rem+1.25rem)] sm:px-space-lg md:pb-space-3xl md:pt-[calc(4rem+1.5rem)] 2xl:px-space-2xl">
        <Outlet />
      </main>

      <NavInferior />
    </div>
  );
}








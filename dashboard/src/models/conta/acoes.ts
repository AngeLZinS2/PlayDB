/**
 * Acoes de conta (entrar/criar/sair/redefinir senha) - fininas por cima do
 * SDK do Firebase, so traduzindo o `error.code` pra uma mensagem que faz
 * sentido na tela. O backend nunca entra nesse fluxo: e tudo direto
 * navegador <-> Firebase.
 *
 * No APK Android (Capacitor), `signInWithPopup` abriria o navegador externo e
 * perderia o `window.opener`; entao delegamos o login Google/GitHub ao plugin
 * nativo `FirebaseAuthentication` e conectamos o Web SDK via `signInWithCredential`.
 */

import { FirebaseError } from "firebase/app";
import {
  createUserWithEmailAndPassword,
  GithubAuthProvider,
  GoogleAuthProvider,
  sendPasswordResetEmail,
  signInWithCredential,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
} from "firebase/auth";
import type { TFunction } from "i18next";

import { auth } from "./cliente";

interface CredencialNativa {
  idToken?: string;
  accessToken?: string;
}

interface CapacitorFirebaseAuthNativo {
  signInWithGoogle(opcoes?: {
    skipNativeAuth?: boolean;
    useCredentialManager?: boolean;
  }): Promise<{ credential?: CredencialNativa | null }>;
  signInWithGithub(opcoes?: {
    skipNativeAuth?: boolean;
  }): Promise<{ credential?: CredencialNativa | null }>;
  signOut(): Promise<void>;
}

interface JanelaCapacitor extends Window {
  Capacitor?: {
    isNativePlatform?: () => boolean;
    getPlatform?: () => string;
    Plugins?: {
      FirebaseAuthentication?: CapacitorFirebaseAuthNativo;
    };
  };
}

function firebaseAuthNativo(): CapacitorFirebaseAuthNativo | null {
  if (typeof window === "undefined") return null;
  const cap = (window as JanelaCapacitor).Capacitor;
  if (!cap?.isNativePlatform?.() || cap.getPlatform?.() !== "android") {
    return null;
  }
  return cap.Plugins?.FirebaseAuthentication ?? null;
}

function ehCancelamentoNativo(erro: unknown): boolean {
  const texto =
    erro instanceof Error
      ? erro.message
      : typeof erro === "object" && erro !== null && "message" in erro
        ? String((erro as { message: unknown }).message)
        : String(erro ?? "");
  return /cancel|12501|status code: 16/i.test(texto);
}

export function mensagemErroConta(erro: unknown, t: TFunction): string {
  const mensagens: Record<string, string> = {
    "auth/invalid-email": t("conta.erros.invalidEmail"),
    "auth/user-disabled": t("conta.erros.userDisabled"),
    "auth/user-not-found": t("conta.erros.userNotFound"),
    "auth/wrong-password": t("conta.erros.wrongPassword"),
    "auth/invalid-credential": t("conta.erros.invalidCredential"),
    "auth/email-already-in-use": t("conta.erros.emailInUse"),
    "auth/weak-password": t("conta.erros.weakPassword"),
    "auth/too-many-requests": t("conta.erros.tooManyRequests"),
    "auth/network-request-failed": t("conta.erros.networkFailed"),
    "auth/popup-closed-by-user": t("conta.erros.popupClosed"),
    "auth/popup-blocked": t("conta.erros.popupBlocked"),
    "auth/cancelled-popup-request": t("conta.erros.popupCancelled"),
    "auth/account-exists-with-different-credential": t("conta.erros.accountExists"),
    "auth/operation-not-allowed": t("conta.erros.operationNotAllowed"),
  };

  if (erro instanceof FirebaseError) {
    return mensagens[erro.code] ?? t("comum.erroGenerico");
  }
  if (typeof erro === "object" && erro !== null && "code" in erro) {
    const codigo = String((erro as { code: unknown }).code);
    if (codigo in mensagens) return mensagens[codigo];
  }
  if (ehCancelamentoNativo(erro)) {
    return t("conta.erros.popupClosed");
  }
  return t("comum.erroGenerico");
}

export function entrarComEmailSenha(email: string, senha: string) {
  return signInWithEmailAndPassword(auth, email, senha);
}

export function criarContaComEmailSenha(email: string, senha: string) {
  return createUserWithEmailAndPassword(auth, email, senha);
}

export async function sairDaConta() {
  const nativo = firebaseAuthNativo();
  if (nativo) {
    await nativo.signOut().catch(() => {});
  }
  return signOut(auth);
}

export function redefinirSenhaPorEmail(email: string) {
  return sendPasswordResetEmail(auth, email);
}

/**
 * Google e GitHub via popup na web e via Firebase Authentication nativo no
 * APK Android - mantém o fluxo inteiro dentro do app e conecta a sessão do
 * Web SDK com `signInWithCredential`.
 */
export async function entrarComGoogle() {
  const nativo = firebaseAuthNativo();
  if (nativo) {
    let resultado: { credential?: CredencialNativa | null };
    try {
      resultado = await nativo.signInWithGoogle({ skipNativeAuth: true });
    } catch (erro) {
      if (ehCancelamentoNativo(erro)) throw erro;
      resultado = await nativo.signInWithGoogle({
        skipNativeAuth: true,
        useCredentialManager: false,
      });
    }
    const idToken = resultado.credential?.idToken;
    const accessToken = resultado.credential?.accessToken;
    if (!idToken && !accessToken) {
      throw new Error("Google sign-in nativo nao devolveu credencial.");
    }
    return signInWithCredential(
      auth,
      GoogleAuthProvider.credential(idToken ?? null, accessToken ?? null),
    );
  }
  return signInWithPopup(auth, new GoogleAuthProvider());
}

export async function entrarComGithub() {
  const nativo = firebaseAuthNativo();
  if (nativo) {
    const resultado = await nativo.signInWithGithub({ skipNativeAuth: true });
    const accessToken = resultado.credential?.accessToken;
    if (!accessToken) {
      throw new Error("GitHub sign-in nativo nao devolveu accessToken.");
    }
    return signInWithCredential(auth, GithubAuthProvider.credential(accessToken));
  }
  return signInWithPopup(auth, new GithubAuthProvider());
}

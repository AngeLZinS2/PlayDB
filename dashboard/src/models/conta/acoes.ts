/**
 * Acoes de conta (entrar/criar/sair/redefinir senha) - fininas por cima do
 * SDK do Firebase, so traduzindo o `error.code` pra uma mensagem que faz
 * sentido na tela. O backend nunca entra nesse fluxo: e tudo direto
 * navegador <-> Firebase.
 *
 * No APK Android (Capacitor com `server.url` remoto), o `native-bridge.js`
 * injeta `window.androidBridge` e `window.Capacitor.nativePromise`, mas NAO
 * expoe `Capacitor.isNativePlatform()` nem `Capacitor.Plugins.FirebaseAuthentication`.
 * Por isso chamamos `Capacitor.nativePromise("FirebaseAuthentication", ...)`
 * diretamente quando `window.androidBridge` esta presente, evitando cair no
 * `signInWithPopup` (que abriria o navegador externo).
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

interface ResultadoAuthNativo {
  credential?: CredencialNativa | null;
}

interface CapacitorFirebaseAuthNativo {
  signInWithGoogle(opcoes?: Record<string, unknown>): Promise<ResultadoAuthNativo>;
  signInWithGithub(opcoes?: Record<string, unknown>): Promise<ResultadoAuthNativo>;
  signOut(opcoes?: Record<string, unknown>): Promise<void>;
}

interface JanelaCapacitor extends Window {
  androidBridge?: unknown;
  Capacitor?: {
    isNativePlatform?: () => boolean;
    getPlatform?: () => string;
    nativePromise?: <T = unknown>(
      pluginName: string,
      methodName: string,
      options?: Record<string, unknown>,
    ) => Promise<T>;
    Plugins?: {
      FirebaseAuthentication?: CapacitorFirebaseAuthNativo;
    };
  };
}

function emApkAndroid(): boolean {
  if (typeof window === "undefined") return false;
  const win = window as JanelaCapacitor;
  if (typeof win.androidBridge !== "undefined") return true;
  return Boolean(
    win.Capacitor?.isNativePlatform?.() && win.Capacitor?.getPlatform?.() === "android",
  );
}

async function chamarFirebaseNativo<T>(
  metodo: keyof CapacitorFirebaseAuthNativo,
  opcoes: Record<string, unknown> = {},
): Promise<T> {
  const win = window as JanelaCapacitor;
  if (typeof win.Capacitor?.nativePromise === "function") {
    return win.Capacitor.nativePromise<T>("FirebaseAuthentication", metodo, opcoes);
  }
  const plugin = win.Capacitor?.Plugins?.FirebaseAuthentication;
  const fn = plugin?.[metodo];
  if (typeof fn === "function") {
    return (fn as (opts?: Record<string, unknown>) => Promise<T>).call(plugin, opcoes);
  }
  throw new Error("Bridge nativa do Firebase Authentication indisponivel neste APK.");
}

function textoErro(erro: unknown): string {
  if (erro instanceof Error) return erro.message;
  if (typeof erro === "object" && erro !== null && "message" in erro) {
    return String((erro as { message: unknown }).message);
  }
  return String(erro ?? "");
}

function ehCancelamentoNativo(erro: unknown): boolean {
  return /cancel|12501|status code: 16/i.test(textoErro(erro));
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
  const msg = textoErro(erro);
  if (/status code: 10\b|DEVELOPER_ERROR/i.test(msg)) {
    return "Configuracao OAuth Android invalida (codigo 10). Verifique o SHA-1 no Firebase Console.";
  }
  if (/Bridge nativa|nao devolveu/i.test(msg)) {
    return msg;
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
  if (emApkAndroid()) {
    await chamarFirebaseNativo<void>("signOut", {}).catch(() => {});
  }
  return signOut(auth);
}

export function redefinirSenhaPorEmail(email: string) {
  return sendPasswordResetEmail(auth, email);
}

/**
 * Google e GitHub via popup na web e via Firebase Authentication nativo no
 * APK Android - mantem o fluxo inteiro dentro do app e conecta a sessao do
 * Web SDK com `signInWithCredential`.
 */
export async function entrarComGoogle() {
  if (emApkAndroid()) {
    let resultado: ResultadoAuthNativo;
    try {
      resultado = await chamarFirebaseNativo<ResultadoAuthNativo>("signInWithGoogle", {
        skipNativeAuth: true,
        useCredentialManager: true,
      });
    } catch (erro) {
      if (ehCancelamentoNativo(erro)) throw erro;
      resultado = await chamarFirebaseNativo<ResultadoAuthNativo>("signInWithGoogle", {
        skipNativeAuth: true,
        useCredentialManager: false,
      });
    }
    const idToken = resultado.credential?.idToken;
    const accessToken = resultado.credential?.accessToken;
    if (!idToken && !accessToken) {
      throw new Error("Google Login nativo nao devolveu credencial.");
    }
    return signInWithCredential(
      auth,
      GoogleAuthProvider.credential(idToken ?? null, accessToken ?? null),
    );
  }
  return signInWithPopup(auth, new GoogleAuthProvider());
}

export async function entrarComGithub() {
  if (emApkAndroid()) {
    const resultado = await chamarFirebaseNativo<ResultadoAuthNativo>("signInWithGithub", {
      skipNativeAuth: true,
    });
    const accessToken = resultado.credential?.accessToken;
    if (!accessToken) {
      throw new Error("GitHub Login nativo nao devolveu credencial.");
    }
    return signInWithCredential(auth, GithubAuthProvider.credential(accessToken));
  }
  return signInWithPopup(auth, new GithubAuthProvider());
}

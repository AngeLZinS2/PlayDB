/// <reference types="@capacitor-firebase/authentication" />
import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'info.playdb.app',
  appName: 'PlayDB',
  webDir: 'www',
  server: {
    url: 'https://playdb.info/painel',
    cleartext: false,
    errorPath: 'offline.html',
    allowNavigation: [
      'playdb.info',
      '*.playdb.info',
      'playdb-d9b04.firebaseapp.com',
    ],
  },
  android: {
    backgroundColor: '#0f1114',
    allowMixedContent: false,
    captureInput: true,
    webContentsDebuggingEnabled: false,
    initialFocus: true,
  },
  plugins: {
    FirebaseAuthentication: {
      skipNativeAuth: true,
      providers: ['google.com', 'github.com'],
    },
  },
};

export default config;

import type { CapacitorConfig } from '@capacitor/cli'

export default {
  appId: 'com.natoony.sheetmusicrestorer',
  appName: 'Sheet Music Restorer',
  webDir: 'dist-ios',
  backgroundColor: '#F6F3EC',
  ios: { contentInset: 'never' }, // the pages keep clear of the notch themselves
} satisfies CapacitorConfig

// Bip Chat — Core: Gerenciador de efeitos sonoros
// Placeholder para efeitos sonoros da interface.
// Nenhum arquivo de áudio é adicionado nesta etapa.
// Os arquivos devem ser colocados em static/sounds/ quando necessário.

export class SoundManager {
  constructor() {
    this.enabled = true;
    this.volume = 0.6;
    this.sounds = {
      'message-sent': null,
      'message-received': null,
      'notification': null,
      'button-click': null,
      'call-incoming': null,
      'call-ended': null,
    };
  }

  play(soundName) {
    if (!this.enabled) return;
    const audio = this.sounds[soundName];
    if (audio) {
      try {
        audio.volume = this.volume;
        audio.play().catch(_ => {});
      } catch (_) {}
    }
  }

  register(soundName, audioElement) {
    this.sounds[soundName] = audioElement;
  }

  setEnabled(enabled) {
    this.enabled = enabled;
  }

  setVolume(volume) {
    this.volume = Math.max(0, Math.min(1, volume));
  }
}

export const soundManager = new SoundManager();

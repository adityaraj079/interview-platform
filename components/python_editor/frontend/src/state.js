export class RunState {
  constructor() { this.remaining = 1; this.active = false; this.loading = true; this.attempt = 0; this.code = ''; }
  edit(code) {
    if (this.active) return false;
    this.code = code;
    if (!code.trim()) { this.remaining = 1; return true; }
    return false;
  }
  get canRun() { return !!this.code.trim() && this.code.length <= 20000 && !this.loading && !this.active && this.remaining === 1; }
  start() {
    if (!this.canRun) return false;
    this.active = true; this.remaining = 0; this.attempt++; return true;
  }
  finish() { this.active = false; }
}

const RUN_LIMIT = 100;
export class RunState {
  constructor() { this.remaining = RUN_LIMIT; this.active = false; this.loading = true; this.attempt = 0; this.code = ''; }
  edit(code) {
    if (this.active) return false;
    this.code = code;
    if (!code.trim()) { this.remaining = RUN_LIMIT; return true; }
    return false;
  }
  get canRun() { return !!this.code.trim() && this.code.length <= 20000 && !this.loading && !this.active && this.remaining > 0; }
  start() {
    if (!this.canRun) return false;
    this.active = true; this.remaining--; this.attempt++; return true;
  }
  finish() { this.active = false; }
}

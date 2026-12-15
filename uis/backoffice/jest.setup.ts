import { TextEncoder } from 'node:util';

class TestHeaders {
  private readonly values = new Map<string, string>();

  constructor(init?: HeadersInit) {
    if (init instanceof TestHeaders) {
      init.forEach((value, name) => this.set(name, value));
    } else if (Array.isArray(init)) {
      init.forEach(([name, value]) => this.set(name, value));
    } else if (init) {
      Object.entries(init).forEach(([name, value]) => this.set(name, String(value)));
    }
  }

  set(name: string, value: string): void {
    this.values.set(name.toLowerCase(), value);
  }

  get(name: string): string | null {
    return this.values.get(name.toLowerCase()) ?? null;
  }

  has(name: string): boolean {
    return this.values.has(name.toLowerCase());
  }

  delete(name: string): void {
    this.values.delete(name.toLowerCase());
  }

  forEach(callback: (value: string, name: string) => void): void {
    this.values.forEach((value, name) => callback(value, name));
  }
}

class TestResponse {
  readonly ok: boolean;

  constructor(private readonly body: string, readonly init: ResponseInit = {}) {
    this.ok = (init.status ?? 200) >= 200 && (init.status ?? 200) < 300;
  }

  get status(): number {
    return this.init.status ?? 200;
  }

  async text(): Promise<string> {
    return this.body;
  }
}

Object.defineProperty(globalThis, 'TextEncoder', { configurable: true, value: TextEncoder });
Object.defineProperty(globalThis, 'Headers', { configurable: true, value: TestHeaders });
Object.defineProperty(globalThis, 'Response', { configurable: true, value: TestResponse });

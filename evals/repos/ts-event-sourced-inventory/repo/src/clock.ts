export class Clock {
  private current: number;

  constructor(start = 0) {
    this.current = start;
  }

  now(): number {
    return this.current;
  }

  advance(seconds: number): number {
    if (seconds < 0) {
      throw new Error("cannot move clock backwards");
    }
    this.current += seconds;
    return this.current;
  }
}

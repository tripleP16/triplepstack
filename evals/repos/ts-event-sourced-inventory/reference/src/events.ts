import type { InventoryEvent } from "./types.ts";

export class EventStore {
  private readonly log: InventoryEvent[] = [];

  get version(): number {
    return this.log.length;
  }

  assertVersion(expectedVersion?: number): void {
    if (expectedVersion !== undefined && expectedVersion !== this.log.length) {
      throw new Error(`version conflict: expected ${expectedVersion}, actual ${this.log.length}`);
    }
  }

  append(event: InventoryEvent, expectedVersion?: number): InventoryEvent {
    this.assertVersion(expectedVersion);
    this.log.push(event);
    return event;
  }

  all(): readonly InventoryEvent[] {
    return [...this.log];
  }
}

import type { InventoryEvent } from "./types.ts";

export class EventStore {
  private readonly log: InventoryEvent[] = [];

  get version(): number {
    return this.log.length;
  }

  append(event: InventoryEvent): InventoryEvent {
    this.log.push(event);
    return event;
  }

  all(): readonly InventoryEvent[] {
    return [...this.log];
  }
}

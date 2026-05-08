export type User = {
  id: string;
  name: string;
};

export function loadUser(id: string): User {
  return {
    id,
    name: "Ada Lovelace",
  };
}

export class UserRepository {
  findById(id: string): User {
    return loadUser(id);
  }
}

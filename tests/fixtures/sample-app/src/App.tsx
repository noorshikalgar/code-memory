import React from "react";
import { loadUser } from "./userService";

export function App() {
  const user = loadUser("ada");
  return <main>{user.name}</main>;
}

export const UserBadge = ({ name }: { name: string }) => {
  return <span>{name}</span>;
};

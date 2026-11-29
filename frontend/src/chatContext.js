import { createContext, useContext } from "react";

export const ChatContext = createContext({ openChat: () => {} });
export const useChat = () => useContext(ChatContext);

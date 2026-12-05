
import { supabase } from "./supabase";

export async function testConnection() {
  console.log("Starting Supabase Test...");

  const { data, error } = await supabase
    .from("membership_plans")
    .select("*")
    .limit(5);

  if (error) {
    console.error("Supabase Error:", error.message);
    return false;
  }

  console.log("Supabase Connected!", data);

  return true;
}

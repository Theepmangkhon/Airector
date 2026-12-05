
import { createClient } from "@supabase/supabase-js";

// Get environment variables
const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabaseKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

// Validate configuration
if (!supabaseUrl || !supabaseKey) {
  throw new Error("Supabase environment variables are missing!");
}

// Create Supabase client
export const supabase = createClient(
  supabaseUrl,
  supabaseKey
);

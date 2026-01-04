import streamlit as st
import pandas as pd
import io

def process_qbo_export(file):
    # Detect file type and read content
    filename = file.name.lower()
    try:
        if filename.endswith('.csv'):
            # Read all rows without header initially to find the structure
            df_raw = pd.read_csv(file, header=None)
        else:
            # Assume Excel for .xls/.xlsx
            df_raw = pd.read_excel(file, header=None)
    except Exception as e:
        return None, f"Error reading file: {e}"

    # 1. FIND THE HEADER ROW
    # We look for the row that contains "Transaction date" (QBO standard)
    # This makes the script robust even if you add/remove lines at the top
    header_row_idx = None
    for idx, row in df_raw.iterrows():
        # Check first 5 columns for the marker
        row_str = row.astype(str).str.lower().tolist()[:10]
        if any("transaction date" in s for s in row_str):
            header_row_idx = idx
            break
    
    if header_row_idx is None:
        return None, "Could not find 'Transaction date' header row. Is this a QBO Detail report?"

    # 2. RELOAD WITH PROPER HEADER
    # Set the columns based on the found row
    df_raw.columns = df_raw.iloc[header_row_idx]
    
    # Slice the dataframe to keep only rows AFTER the header
    df = df_raw.iloc[header_row_idx + 1:].copy()
    
    # 3. FIX THE HIERARCHY (The "Vibe Killer" Step)
    # In QBO exports, the Category (e.g. "Channel Sales") sits in the first column
    # on its own row, usually leaving the Date column empty.
    # We create a new column 'Profit and Loss Accounts' by taking the first column
    # and "forward filling" it down to the transaction rows.
    
    # Identify the first column (usually unnamed or blank in header)
    first_col = df.columns[0]
    
    # Create our target column. Replace empty strings/spaces with NaN for fillna to work
    df['Profit and Loss Accounts'] = df[first_col].replace(r'^\s*$', pd.NA, regex=True)
    
    # Forward fill: This takes "Channel Sales" and drags it down to every transaction row below it
    df['Profit and Loss Accounts'] = df['Profit and Loss Accounts'].ffill()

    # 4. CLEAN & FILTER
    # We only want rows that have a valid Date. 
    # QBO "Header" rows (like "Ordinary Income") and "Total" rows usually have no Date.
    
    # Standardize column names for easier access
    df.columns = [str(c).strip() for c in df.columns]
    
    # Filter: Drop rows where "Transaction date" is empty
    df = df[df['Transaction date'].notna()]
    
    # Filter: Drop rows that might be "Total for..." subtotals if they somehow have a date
    # (Rare, but safety first)
    if 'Memo/Description' in df.columns:
        df = df[~df['Memo/Description'].astype(str).str.contains("Total for", na=False)]

    # 5. SELECT & REORDER COLUMNS
    # Match the "2025" clean format you provided
    target_cols = [
        'Profit and Loss Accounts',
        'Transaction date',
        'Transaction type',
        'Num',
        'Name',
        'Memo/Description',
        'Item split account',
        'Amount'
    ]
    
    # Only keep columns that actually exist (intersection) to prevent errors
    final_cols = [c for c in target_cols if c in df.columns]
    df_final = df[final_cols]

    return df_final, None

# --- STREAMLIT UI ---
st.set_page_config(page_title="QBO Flattener", layout="centered")
st.title("QBO Report Flattener")
st.markdown("Drop your messy **Profit and Loss Detail** (Excel or CSV) below. Get a clean, flat CSV back.")

uploaded_file = st.file_uploader("Upload QBO Export", type=['csv', 'xlsx', 'xls'])

if uploaded_file is not None:
    with st.spinner("Flattening hierarchy..."):
        df_clean, error = process_qbo_export(uploaded_file)
        
        if error:
            st.error(error)
        else:
            st.success(f"Processed {len(df_clean)} transaction rows!")
            
            # Preview
            st.dataframe(df_clean.head())
            
            # Convert to CSV for download
            csv_buffer = io.BytesIO()
            df_clean.to_csv(csv_buffer, index=False)
            
            st.download_button(
                label="Download Flattened CSV",
                data=csv_buffer.getvalue(),
                file_name="QBO_Flattened_Export.csv",
                mime="text/csv"
            )

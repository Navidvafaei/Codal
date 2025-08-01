import os

def list_project_structure(root_dir: str, output_filename: str = "project_structure.txt"):
    """
    Lists all directories and files within a given root directory,
    and saves the output to a specified text file.

    Args:
        root_dir (str): The absolute path to the project's root directory.
        output_filename (str): The name of the file where the structure will be saved.
                               Defaults to "project_structure.txt".
    """
    if not os.path.exists(root_dir):
        print(f"Error: The specified root directory does not exist: {root_dir}")
        return

    output_path = os.path.join(root_dir, output_filename)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(f"Listing contents of project root: {root_dir}\n\n")
        f.write("--- Project Structure ---\n")

        for dirpath, dirnames, filenames in os.walk(root_dir):
            # Calculate the current depth for indentation
            depth = dirpath.replace(root_dir, '').count(os.sep)
            indent = '    ' * depth # 4 spaces per level of depth

            # Write the current directory
            f.write(f"{indent}📁 {os.path.basename(dirpath)}/\n")

            # Write files in the current directory
            for filename in filenames:
                f.write(f"{indent}    📄 {filename}\n")

        f.write("\n--- End of Structure ---\n")

    print(f"\n✅ Project structure saved to: {output_path}")

if __name__ == "__main__":
    # IMPORTANT: Set this to the actual absolute path of your 'codal_scrapper' directory.
    # For example: r'C:\Users\YourUser\Documents\codal_scrapper'
    # Or: '/home/youruser/projects/codal_scrapper'
    PROJECT_ROOT_DIR = r'C:\Users\Administrator\Documents\codal_scrapper' # <--- UPDATE THIS PATH
    
    # You can specify a different output filename if you wish
    OUTPUT_FILE = "my_codal_scrapper_structure.txt" 

    list_project_structure(PROJECT_ROOT_DIR, OUTPUT_FILE)

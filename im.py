import json
with open('$INV') as f:
    for line in f:
      e = json.loads(line)
      if e.get('pdf_status') == 'ok':
          print(e['file_path'])
          break


  magic-pdf -p /data/gaoxu/corrosionpipeline/engineering protection and integraty/2025_Protection_of_copper_with_IFKhAN_125_chamber_corrosion_inhibitor.pdf -o /tmp/test_mineru_output


cd ./agenticMlab/Agentic-Lab-main/backend
export EA_DEFAULT_CONFIG="./agenticMlab/Agentic-Lab-main/backend/easyagent.yaml"
export LITELLM_MODEL="deepseek-chat"
export MCP_LITERATURE_TOKEN="lit-demo-token"
export NO_PROXY="localhost,127.0.0.1"
export no_proxy="localhost,127.0.0.1"
# 如果脚本也检查 API key，再补这行
export DEEPSEEK_API_KEY="sk-2dbdb7afebd64adebcfb7a2587d9e439"

bash scripts/check_mcp_lab_e2e.sh
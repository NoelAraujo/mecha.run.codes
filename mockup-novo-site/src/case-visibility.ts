// Regras puras para visibilidade independente dos casos de teste no editor e na visualização docente.

export interface VisibilidadeCaso {
  mostrarEntrada: boolean;
  mostrarEsperado: boolean;
  mostrarObtido: boolean;
}

export interface CasoComVisibilidade {
  visivel: boolean;
  mostrarEntrada?: boolean;
  mostrarEsperado?: boolean;
  mostrarObtido?: boolean;
}

export function visibilidadeDoCaso(caso: CasoComVisibilidade): VisibilidadeCaso {
  return {
    mostrarEntrada: caso.mostrarEntrada ?? caso.visivel,
    mostrarEsperado: caso.mostrarEsperado ?? caso.visivel,
    mostrarObtido: caso.mostrarObtido ?? caso.visivel,
  };
}

export function aplicarVisibilidadeNoCaso(
  caso: CasoComVisibilidade,
  patch: Partial<VisibilidadeCaso>,
): VisibilidadeCaso {
  const atual = visibilidadeDoCaso(caso);
  const proximo: VisibilidadeCaso = {
    mostrarEntrada: patch.mostrarEntrada ?? atual.mostrarEntrada,
    mostrarEsperado: patch.mostrarEsperado ?? atual.mostrarEsperado,
    mostrarObtido: patch.mostrarObtido ?? atual.mostrarObtido,
  };
  caso.mostrarEntrada = proximo.mostrarEntrada;
  caso.mostrarEsperado = proximo.mostrarEsperado;
  caso.mostrarObtido = proximo.mostrarObtido;
  caso.visivel = proximo.mostrarEntrada || proximo.mostrarEsperado || proximo.mostrarObtido;
  return proximo;
}

export function resumoVisibilidadeCaso(
  v: VisibilidadeCaso,
): { rotulo: string; tom: '' | 'info'; detalhe: string } {
  const itens: string[] = [];
  if (v.mostrarEntrada) itens.push('Entrada');
  if (v.mostrarEsperado) itens.push('Saída esperada');
  if (v.mostrarObtido) itens.push('Saída do aluno');
  if (itens.length === 0) {
    return { rotulo: 'Fechado', tom: '', detalhe: 'Oculto para alunos' };
  }
  if (itens.length === 3) {
    return {
      rotulo: 'Visível',
      tom: 'info',
      detalhe: 'Entrada, saída esperada e saída do aluno visíveis',
    };
  }
  return {
    rotulo: 'Parcial',
    tom: 'info',
    detalhe: `Mostra ao aluno: ${itens.join(', ')}`,
  };
}
